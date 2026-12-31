/* Jumper wires on breadboards.
 *
 * The board joins whole strips; what is left is to tie the strips of a net
 * together with wires that touch only their two end holes.  Nets never compete
 * for holes, they only share the view from above: a wire costs its length plus
 * penalties for crossing wires, hiding legs and running over parts.  Each net
 * becomes a cheapest spanning tree over its strips; then nets are re-laid one
 * at a time while that lowers the total. */
#include "internal.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct { double x, y; } point;
typedef struct { ki_hole a, b; point p, q; } segment;
typedef struct { point lo, hi; } box;
typedef struct { segment *v; int n; } segments;
typedef struct { int *holes; int n; bool rail; } cluster;      /* holes ascending */
typedef struct { cluster *v; int n; bool has_rail; } clusters;

typedef struct {
    const ki_board *b;
    const ki_route_options *o;
    unsigned char *pin, *taken, *covered;   /* per hole */
    ki_hole *pins; point *pins_at; int n_pins;
    segments fixed, parts;
    box *ics; int n_ics;
    int *parent;                            /* strips joined by existing wires */
} bridger;

/* ── Geometry ── */

static double side(point p, point q, point r) {
    return (q.x - p.x) * (r.y - p.y) - (q.y - p.y) * (r.x - p.x);
}

static bool cross(point p, point q, point r, point s) {
    return side(p, q, r) * side(p, q, s) < -KI_EPS && side(r, s, p) * side(r, s, q) < -KI_EPS;
}

/* Does h lie beneath the segment, its ends excepted? */
static bool on(point h, point p, point q) {
    double dx = q.x - p.x, dy = q.y - p.y, len2 = dx * dx + dy * dy;
    if (len2 < KI_EPS) return false;
    double t = ((h.x - p.x) * dx + (h.y - p.y) * dy) / len2;
    if (!(KI_EPS < t && t < 1 - KI_EPS)) return false;
    double s = side(p, q, h);
    return s * s / len2 < 0.3 * 0.3;
}

static bool clip(double start, double delta, double lo, double hi, double *t0, double *t1) {
    if (fabs(delta) < KI_EPS) return lo + KI_EPS < start && start < hi - KI_EPS;
    double a = (lo - start) / delta, b = (hi - start) / delta;
    *t0 = fmax(*t0, fmin(a, b));
    *t1 = fmin(*t1, fmax(a, b));
    return true;
}

static bool over_box(point p, point q, box k) {
    if (k.hi.x - k.lo.x < KI_EPS || k.hi.y - k.lo.y < KI_EPS)   /* pins in one row */
        return cross(p, q, k.lo, k.hi);
    double t0 = 0, t1 = 1;
    return clip(p.x, q.x - p.x, k.lo.x, k.hi.x, &t0, &t1)
        && clip(p.y, q.y - p.y, k.lo.y, k.hi.y, &t0, &t1) && t1 - t0 > KI_EPS;
}

static point at(const bridger *w, ki_hole h) {
    point p;
    ki_board_pad_mm(w->b, h.row, h.col, &p.x, &p.y);
    return (point){ p.x / w->b->pitch, p.y / w->b->pitch };
}

static segment make_segment(const bridger *w, ki_hole a, ki_hole b) {
    return (segment){ a, b, at(w, a), at(w, b) };
}

static void append(segments *s, segment x) {
    s->v = ki__grow(s->v, s->n, sizeof *s->v);
    s->v[s->n++] = x;
}

/* ── Cost ── */

static double length(point p, point q) {
    double dx = q.x - p.x, dy = q.y - p.y;
    return sqrt(dx * dx + dy * dy);
}

static bool same(ki_hole a, ki_hole b) { return a.row == b.row && a.col == b.col; }

static double against(const bridger *w, const segment *s, const segment *t, int n, double cost) {
    for (int i = 0; i < n; i++) {
        cost += w->o->crossing * cross(s->p, s->q, t[i].p, t[i].q);
        cost += w->o->covers * (on(t[i].p, s->p, s->q) + on(t[i].q, s->p, s->q)
                                + on(s->p, t[i].p, t[i].q) + on(s->q, t[i].p, t[i].q));
    }
    return cost;
}

static double wire_cost(const bridger *w, const segment *s, const segments *others,
                        const segment *own, int n_own) {
    double cost = length(s->p, s->q);
    if (s->a.row != s->b.row && s->a.col != s->b.col) cost += w->o->diagonal;
    cost += w->o->under_part * (w->covered[hole_id(w->b, s->a)] + w->covered[hole_id(w->b, s->b)]);
    int hidden = 0;
    for (int i = 0; i < w->n_pins; i++)
        hidden += !same(w->pins[i], s->a) && !same(w->pins[i], s->b) && on(w->pins_at[i], s->p, s->q);
    cost += w->o->covers * hidden;
    cost = against(w, s, w->fixed.v, w->fixed.n, cost);
    cost = against(w, s, others->v, others->n, cost);
    cost = against(w, s, own, n_own, cost);
    for (int i = 0; i < w->parts.n; i++)
        cost += w->o->over_part * cross(s->p, s->q, w->parts.v[i].p, w->parts.v[i].q);
    for (int i = 0; i < w->n_ics; i++) cost += w->o->over_ic * over_box(s->p, s->q, w->ics[i]);
    return cost;
}

static double net_cost(const bridger *w, const segments *net, const clusters *c, const segments *others) {
    double total = 0;
    for (int k = 0; k < net->n; k++) {
        const segment *s = &net->v[k];
        total += wire_cost(w, s, others, net->v, k);
        bool railed = false;
        for (int i = 0; i < c->n && c->has_rail && !railed; i++)
            for (int h = 0; h < c->v[i].n && c->v[i].rail && !railed; h++)
                railed = c->v[i].holes[h] == hole_id(w->b, s->a) || c->v[i].holes[h] == hole_id(w->b, s->b);
        if (c->has_rail && !railed) total += w->o->off_rail;
    }
    return total;
}

/* Correctly rounded to six decimals, so that equal costs compare equal. */
static double round6(double x) {
    double y = x * 1e6, r = rint(y);
    if (fabs(fabs(y - r) - 0.5) > 1e-3) return r / 1e6;
    char text[64];
    snprintf(text, sizeof text, "%.6f", x);
    return strtod(text, NULL);
}

/* ── Strips ── */

static int root(bridger *w, int s) {
    while (w->parent[s] != s) s = w->parent[s] = w->parent[w->parent[s]];
    return s;
}

static clusters find_clusters(bridger *w, const netdef *d) {
    const ki_board *b = w->b;
    int holes = b->rows * b->cols;
    unsigned char *is_pad = ki__alloc((size_t)holes, 1), *seen = ki__alloc((size_t)holes, 1);
    for (int i = 0; i < d->n_pads; i++) is_pad[hole_id(b, d->pads[i])] = 1;
    clusters c = { 0 };
    for (int h = 0; h < holes; h++) {
        int r = is_pad[h] ? root(w, ki__strip(b, h)) : -1;
        if (r < 0 || seen[r]) continue;
        seen[r] = 1;
        cluster k = { 0 };
        for (int x = 0; x < holes; x++) {
            if (root(w, ki__strip(b, x)) != r) continue;
            k.holes = ki__grow(k.holes, k.n, sizeof *k.holes);
            k.holes[k.n++] = x;
            if (b->row_kind[x / b->cols] == ROW_BUS) k.rail = c.has_rail = true;
        }
        c.v = ki__grow(c.v, c.n, sizeof *c.v);
        c.v[c.n++] = k;
    }
    free(is_pad); free(seen);
    return c;
}

/* ── Spanning tree of one net ── */

typedef struct { double cost; int span, lo, hi, i, j; } candidate;

static bool better(const candidate *x, const candidate *y) {
    if (x->cost != y->cost) return x->cost < y->cost;
    if (x->span != y->span) return x->span < y->span;
    if (x->lo != y->lo) return x->lo < y->lo;
    if (x->hi != y->hi) return x->hi < y->hi;
    if (x->i != y->i) return x->i < y->i;
    return x->j < y->j;
}

static void take(int *free_holes, int *n, int hole) {
    int k = 0;
    for (int i = 0; i < *n; i++) if (free_holes[i] != hole) free_holes[k++] = free_holes[i];
    *n = k;
}

static bool contains(const int *v, int n, int x) {
    for (int i = 0; i < n; i++) if (v[i] == x) return true;
    return false;
}

/* A strip has few free holes and each wire uses one.  A strip is therefore
 * only attached if the tree keeps a free hole while others still wait.
 * Returns false if there are not enough holes. */
static bool lay_net(const bridger *w, const clusters *c, const segments *others, segments *out) {
    *out = (segments){ 0 };
    if (c->n < 2) return true;
    int **avail = ki__alloc((size_t)c->n, sizeof *avail), *n = ki__alloc((size_t)c->n, sizeof *n);
    bool *in_tree = ki__alloc((size_t)c->n, sizeof *in_tree);
    int total = 0, start = 0;
    bool ok = true;
    for (int i = 0; i < c->n; i++) {
        avail[i] = ki__alloc((size_t)c->v[i].n, sizeof **avail);
        for (int k = 0; k < c->v[i].n; k++)
            if (!w->taken[c->v[i].holes[k]]) avail[i][n[i]++] = c->v[i].holes[k];
        total += n[i];
        if (!n[i]) ok = false;
        if (n[i] > n[start]) start = i;
    }
    ok = ok && total >= 2 * (c->n - 1);
    in_tree[start] = true;
    for (int waiting = c->n - 1; ok && waiting; waiting--) {
        int slots = 0;
        for (int i = 0; i < c->n; i++) if (in_tree[i]) slots += n[i];
        candidate best = { 0 };
        bool found = false;
        for (int j = 0; j < c->n; j++) {
            if (in_tree[j] || (waiting > 1 && slots + n[j] - 2 < 1)) continue;
            for (int i = 0; i < c->n; i++) {
                if (!in_tree[i]) continue;
                double extra = c->has_rail && !c->v[i].rail && !c->v[j].rail ? w->o->off_rail : 0.0;
                for (int x = 0; x < n[i]; x++)
                    for (int y = 0; y < n[j]; y++) {
                        int a = avail[i][x], b = avail[j][y];
                        segment s = make_segment(w, id_hole(w->b, a), id_hole(w->b, b));
                        if (found && length(s.p, s.q) + extra > best.cost + KI_EPS) continue;
                        candidate k = {
                            round6(wire_cost(w, &s, others, out->v, out->n) + extra),
                            abs(s.a.col - s.b.col), a < b ? a : b, a < b ? b : a, i, j };
                        if (!found || better(&k, &best)) { best = k; found = true; }
                    }
            }
        }
        if (!found) { ok = false; break; }
        bool lo_first = contains(avail[best.i], n[best.i], best.lo);
        int a = lo_first ? best.lo : best.hi, b = lo_first ? best.hi : best.lo;
        take(avail[best.i], &n[best.i], a);
        take(avail[best.j], &n[best.j], b);
        /* A rail is where the wire ends, not where it starts. */
        if (w->b->row_kind[a / w->b->cols] == ROW_BUS) { int t = a; a = b; b = t; }
        append(out, make_segment(w, id_hole(w->b, a), id_hole(w->b, b)));
        in_tree[best.j] = true;
    }
    for (int i = 0; i < c->n; i++) free(avail[i]);
    free(avail); free(n); free(in_tree);
    return ok;
}

/* ── Setup ── */

typedef struct { bridger *w; } cover_context;
static bool cover(void *ctx, ki_hole h) {
    bridger *w = ((cover_context *)ctx)->w;
    w->covered[hole_id(w->b, h)] = 1;
    return true;
}

static void survey(bridger *w, const ki_project *p) {
    const ki_board *b = w->b;
    int holes = b->rows * b->cols;
    for (int c = 0; c < p->n_comps; c++) {
        const component *k = &p->comps[c];
        ki__body(k, k->row, k->col, k->turns, cover, &(cover_context){ w });
        box x = { { INFINITY, INFINITY }, { -INFINITY, -INFINITY } };
        for (int i = 0; i < k->n; i++) {
            ki_hole h = ki__pin(k, i);
            point q = at(w, h);
            w->pin[hole_id(b, h)] = 1;
            x.lo = (point){ fmin(x.lo.x, q.x), fmin(x.lo.y, q.y) };
            x.hi = (point){ fmax(x.hi.x, q.x), fmax(x.hi.y, q.y) };
        }
        if (k->n == 2) {
            append(&w->parts, make_segment(w, ki__pin(k, 0), ki__pin(k, 1)));
        } else if (k->n) {
            w->ics = ki__grow(w->ics, w->n_ics, sizeof *w->ics);
            w->ics[w->n_ics++] = x;
        }
    }
    for (int h = 0; h < holes; h++) {
        if (!w->pin[h]) continue;
        w->covered[h] = 0;
        w->taken[h] = 1;
        w->pins = ki__grow(w->pins, w->n_pins, sizeof *w->pins);
        w->pins_at = ki__grow(w->pins_at, w->n_pins, sizeof *w->pins_at);
        w->pins[w->n_pins] = id_hole(b, h);
        w->pins_at[w->n_pins] = at(w, id_hole(b, h));
        w->n_pins++;
    }
    for (int h = 0; h < holes; h++) w->parent[h] = h;
    for (int i = 0; i < p->n_wires; i++) {
        const pwire *k = &p->wires[i];
        if (k->n < 2) continue;
        int first = ki__strip(b, hole_id(b, k->path[0]));
        for (int j = 1; j < k->n; j++) {
            append(&w->fixed, make_segment(w, k->path[j - 1], k->path[j]));
            int other = root(w, ki__strip(b, hole_id(b, k->path[j])));
            w->parent[root(w, first)] = other;
        }
        w->taken[hole_id(b, k->path[0])] = w->taken[hole_id(b, k->path[k->n - 1])] = 1;
    }
}

/* ── All nets ── */

typedef struct { const char *name; int n, net; } rank;

static int by_rank(const void *a, const void *b) {
    const rank *x = a, *y = b;
    if (x->n != y->n) return x->n < y->n ? -1 : 1;
    int k = 0;
    const unsigned char *p = (const unsigned char *)x->name, *q = (const unsigned char *)y->name;
    while (p[k] && p[k] == q[k]) k++;
    if (p[k] != q[k]) return p[k] < q[k] ? -1 : 1;
    return x->net - y->net;
}

static void gather(segments *all, const segments *laid, int n, int skip) {
    all->n = 0;
    for (int i = 0; i < n; i++)
        for (int k = 0; i != skip && k < laid[i].n; k++) append(all, laid[i].v[k]);
}

void ki__route_bridges(ki_routing *out, const ki_project *p, const ki_nets *nets,
                       const ki_route_options *o) {
    const ki_board *b = p->board;
    size_t H = (size_t)(b->rows * b->cols), S = (size_t)nets->n;
    bridger w = {
        .b = b, .o = o, .pin = ki__alloc(H, 1), .taken = ki__alloc(H, 1),
        .covered = ki__alloc(H, 1), .parent = ki__alloc(H, sizeof(int)),
    };
    survey(&w, p);

    rank *order = ki__alloc(S, sizeof *order);
    clusters *c = ki__alloc(S, sizeof *c);          /* by net */
    segments *laid = ki__alloc(S, sizeof *laid);    /* by position in order */
    segments others = { 0 };
    int n = 0;
    for (int i = 0; i < nets->n; i++) {
        if (nets->v[i].n_pads < 2) continue;
        c[i] = find_clusters(&w, &nets->v[i]);
        order[n++] = (rank){ nets->v[i].name, c[i].n, i };
    }
    if (n) qsort(order, (size_t)n, sizeof *order, by_rank);

    bool ok = true;
    for (int i = 0; i < n && ok; i++) {
        gather(&others, laid, i, -1);
        ok = lay_net(&w, &c[order[i].net], &others, &laid[i]);
        if (!ok) {
            ki__fail(out, "Net '%s': no free hole left for a jumper wire — "
                          "move a part to free up a hole in its strip", order[i].name);
            ki__emit(out, KI_NET_FAILED, 0, order[i].net, NULL);
        }
    }
    for (int pass = 0, changed = 1; ok && changed && pass < o->max_passes; pass++) {
        changed = 0;
        for (int i = 0; i < n; i++) {
            const clusters *k = &c[order[i].net];
            gather(&others, laid, n, i);
            double before = net_cost(&w, &laid[i], k, &others);
            segments fresh;
            if (lay_net(&w, k, &others, &fresh) && net_cost(&w, &fresh, k, &others) < before - KI_EPS) {
                free(laid[i].v);
                laid[i] = fresh;
                changed = 1;
            } else {
                free(fresh.v);
            }
        }
    }
    for (int net = 0; ok && net < nets->n; net++) {     /* in the caller's order */
        if (nets->v[net].n_pads < 2) continue;
        int i = 0;
        while (order[i].net != net) i++;
        ki__emit(out, KI_NET_STARTED, 0, net, NULL);
        for (int k = 0; k < laid[i].n; k++) {
            ki_wire x = ki__wire(out, net, o->layer, (ki_hole[]){ laid[i].v[k].a, laid[i].v[k].b }, 2);
            ki__push_wire(out, x);
            ki__emit(out, KI_WIRE_ADDED, 0, net, &x);
        }
        ki__emit(out, KI_NET_ROUTED, 0, net, NULL);
    }

    for (int i = 0; i < nets->n; i++) {
        for (int k = 0; k < c[i].n; k++) free(c[i].v[k].holes);
        free(c[i].v); free(laid[i].v);
    }
    free(c); free(laid); free(order); free(others.v);
    free(w.pin); free(w.taken); free(w.covered); free(w.parent);
    free(w.pins); free(w.pins_at); free(w.fixed.v); free(w.parts.v); free(w.ics);
}
