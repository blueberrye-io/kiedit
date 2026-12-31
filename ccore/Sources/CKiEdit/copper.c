/* Negotiated-congestion routing (PathFinder) for perfboards.
 *
 * Every pass rips up and reroutes each net.  Nets may overlap, but shared
 * holes get dearer from pass to pass until no two nets share one.  Within a
 * net the tree grows terminal by terminal, and a branch may start anywhere on
 * the tree.  Layer 1 is the jumper side, reached through a via. */
#include "internal.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { DIRS = 5, NO_DIR = 4 };      /* up, down, left, right, none yet */
static const int DR[4] = { -1, 1, 0, 0 }, DC[4] = { 0, 0, -1, 1 };

typedef struct { double f, cost; int seq, state; } item;

typedef struct {
    ki_routing *out;
    const ki_board *b;
    const ki_nets *nets;
    const ki_route_options *o;
    int holes, layers;
    unsigned char *obstacle;        /* per hole */
    unsigned char *own, *tree;      /* per hole, for the net at hand */
    double *surcharge;              /* per node = hole + layer * holes */
    int *dist;                      /* per hole: steps to the target */
    double *g;                      /* per state = node * DIRS + direction */
    int *from;
    item *heap; int n_heap, cap, seq;
    int *path; int n_path;          /* nodes of the last search */
} search;

typedef struct { ki_wire *wires; int n_wires; int *nodes, n_nodes; bool routed; } route;

/* ── Heap ordered by (f, cost, insertion) ── */

static bool before(const item *a, const item *b) {
    if (a->f != b->f) return a->f < b->f;
    if (a->cost != b->cost) return a->cost < b->cost;
    return a->seq < b->seq;
}

static void push(search *s, double f, double cost, int state) {
    if (s->n_heap == s->cap) {
        s->cap = s->cap ? 2 * s->cap : 256;
        s->heap = realloc(s->heap, (size_t)s->cap * sizeof *s->heap);
        if (!s->heap) abort();
    }
    item it = { f, cost, s->seq++, state };
    int i = s->n_heap++;
    for (int up; i && before(&it, &s->heap[up = (i - 1) / 2]); i = up) s->heap[i] = s->heap[up];
    s->heap[i] = it;
}

static item pop(search *s) {
    item top = s->heap[0], last = s->heap[--s->n_heap];
    int i = 0;
    for (int k; (k = 2 * i + 1) < s->n_heap; i = k) {
        if (k + 1 < s->n_heap && before(&s->heap[k + 1], &s->heap[k])) k++;
        if (!before(&s->heap[k], &last)) break;
        s->heap[i] = s->heap[k];
    }
    s->heap[i] = last;
    return top;
}

/* ── A* from the tree to one terminal ── */

static void relax(search *s, int from, int to, double cost) {
    if (!(cost < s->g[to])) return;
    s->g[to] = cost;
    s->from[to] = from;
    push(s, cost + s->dist[to / DIRS % s->holes], cost, to);
}

static bool find_path(search *s, int target) {
    const ki_board *b = s->b;
    ki_hole t = id_hole(b, target);
    int states = s->holes * s->layers * DIRS;
    if (s->tree[target]) {                          /* already on the tree */
        s->path[0] = target;
        s->n_path = 1;
        return true;
    }
    for (int i = 0; i < states; i++) { s->g[i] = INFINITY; s->from[i] = -1; }
    s->n_heap = s->seq = 0;
    for (int h = 0; h < s->holes; h++) {
        ki_hole p = id_hole(b, h);
        s->dist[h] = abs(p.row - t.row) + abs(p.col - t.col);
    }
    for (int h = 0; h < s->holes; h++)
        if (s->tree[h]) {
            s->g[h * DIRS + NO_DIR] = 0;
            push(s, s->dist[h], 0, h * DIRS + NO_DIR);
        }
    while (s->n_heap) {
        item it = pop(s);
        int node = it.state / DIRS, dir = it.state % DIRS;
        if (node == target) {                       /* wires end on the base layer */
            s->n_path = 0;
            for (int x = it.state; x >= 0; x = s->from[x]) s->path[s->n_path++] = x / DIRS;
            for (int i = 0, j = s->n_path - 1; i < j; i++, j--) {
                int x = s->path[i]; s->path[i] = s->path[j]; s->path[j] = x;
            }
            return true;
        }
        if (it.cost > s->g[it.state]) continue;
        int hole = node % s->holes, layer = node / s->holes;
        ki_hole p = id_hole(b, hole);
        for (int d = 0; d < 4; d++) {
            if (!ki_board_in_bounds(b, p.row + DR[d], p.col + DC[d])) continue;
            int next = hole + DR[d] * b->cols + DC[d];
            if (s->obstacle[next] && !s->own[next]) continue;
            int n = next + layer * s->holes;
            double step = 1.0 + s->surcharge[n];
            if (dir != NO_DIR && d != dir) step += s->o->bend_penalty;
            relax(s, it.state, n * DIRS + d, it.cost + step);
        }
        if (s->layers == 2) {                       /* a via keeps the direction */
            int n = hole + (1 - layer) * s->holes;
            relax(s, it.state, n * DIRS + dir, it.cost + (s->o->via_penalty + s->surcharge[n]));
        }
    }
    return false;
}

/* ── One net ── */

static int by_int(const void *a, const void *b) {
    int x = *(const int *)a, y = *(const int *)b;
    return (x > y) - (x < y);
}

static int unique(int *v, int n) {
    if (n) qsort(v, (size_t)n, sizeof *v, by_int);
    int k = 0;
    for (int i = 0; i < n; i++) if (!k || v[k - 1] != v[i]) v[k++] = v[i];
    return k;
}

static void add_segments(search *s, route *r, int net) {
    ki_hole *seg = ki__alloc((size_t)s->n_path, sizeof *seg);
    for (int i = 0; i < s->n_path;) {
        int layer = s->path[i] / s->holes, n = 0;
        /* A via hole ends one segment and starts the next. */
        for (; i < s->n_path && s->path[i] / s->holes == layer; i++)
            seg[n++] = id_hole(s->b, s->path[i] % s->holes);
        if (n < 2) continue;
        r->wires = ki__grow(r->wires, r->n_wires, sizeof *r->wires);
        r->wires[r->n_wires++] =
            ki__wire(s->out, net, layer ? 1 - s->o->layer : s->o->layer, seg, n);
    }
    free(seg);
}

/* Is hole h an end of one of the wires on the given layer? */
static bool ends_at(const ki_wire *w, int n, int layer, ki_hole h) {
    for (int i = 0; i < n; i++) {
        if (w[i].layer != layer) continue;
        ki_hole p = w[i].path[0], q = w[i].path[w[i].n - 1];
        if ((p.row == h.row && p.col == h.col) || (q.row == h.row && q.col == h.col)) return true;
    }
    return false;
}

/* Wires are soldered only at their ends: split one where a wire of the other
 * layer taps it midway. */
static void solder_taps(search *s, route *r) {
    ki_wire *old = r->wires;
    int n = r->n_wires;
    r->wires = NULL;
    r->n_wires = 0;
    for (int k = 0; k < n; k++) {
        ki_wire w = old[k];
        for (int i = 1, start = 0; i < w.n; i++) {
            if (i < w.n - 1 && !ends_at(old, n, 1 - w.layer, w.path[i])) continue;
            r->wires = ki__grow(r->wires, r->n_wires, sizeof *r->wires);
            r->wires[r->n_wires++] = start == 0 && i == w.n - 1 ? w
                : ki__wire(s->out, w.net, w.layer, w.path + start, i - start + 1);
            start = i;
        }
    }
    free(old);
}

static route route_net(search *s, int net) {
    const netdef *d = &s->nets->v[net];
    route r = { .routed = true };
    int *pads = ki__alloc((size_t)d->n_pads, sizeof *pads);
    for (int i = 0; i < d->n_pads; i++) pads[i] = hole_id(s->b, d->pads[i]);
    int n = unique(pads, d->n_pads);
    if (n < 2) { free(pads); return r; }

    memset(s->own, 0, (size_t)s->holes);
    memset(s->tree, 0, (size_t)s->holes);
    for (int i = 0; i < n; i++) s->own[pads[i]] = 1;

    /* Distance of each open terminal to the tree, kept up to date. */
    int *gap_to = ki__alloc((size_t)n, sizeof *gap_to);
    s->tree[pads[0]] = 1;
    for (int j = 1; j < n; j++) {
        ki_hole p = id_hole(s->b, pads[0]), q = id_hole(s->b, pads[j]);
        gap_to[j] = abs(p.row - q.row) + abs(p.col - q.col);
    }
    for (int joined = 1; joined < n; joined++) {
        int best = 0;
        for (int j = 1; j < n; j++)
            if (gap_to[j] >= 0 && (!best || gap_to[j] < gap_to[best])) best = j;
        if (!find_path(s, pads[best])) { r.routed = false; break; }
        add_segments(s, &r, net);
        gap_to[best] = -1;
        for (int i = 0; i < s->n_path; i++) {
            r.nodes = ki__grow(r.nodes, r.n_nodes, sizeof *r.nodes);
            r.nodes[r.n_nodes++] = s->path[i];
            int h = s->path[i] % s->holes;
            s->tree[h] = 1;
            ki_hole p = id_hole(s->b, h);
            for (int j = 1; j < n; j++) {
                ki_hole q = id_hole(s->b, pads[j]);
                int dist = abs(p.row - q.row) + abs(p.col - q.col);
                if (gap_to[j] >= 0 && dist < gap_to[j]) gap_to[j] = dist;
            }
        }
    }
    r.n_nodes = unique(r.nodes, r.n_nodes);
    solder_taps(s, &r);
    free(gap_to); free(pads);
    return r;
}

static void drop(route *r) {
    free(r->wires); free(r->nodes);
    *r = (route){ 0 };
}

static bool same_wires(const route *a, const route *b) {
    if (a->n_wires != b->n_wires) return false;
    for (int i = 0; i < a->n_wires; i++) {
        const ki_wire *p = &a->wires[i], *q = &b->wires[i];
        if (p->layer != q->layer || p->n != q->n
            || memcmp(p->path, q->path, (size_t)p->n * sizeof *p->path)) return false;
    }
    return true;
}

/* ── Order: boxed-in nets first, then the tightest ── */

typedef struct { int net, boxed, span; } rank;

static int by_rank(const void *a, const void *b) {
    const rank *x = a, *y = b;
    if (x->boxed != y->boxed) return x->boxed > y->boxed ? -1 : 1;
    if (x->span != y->span) return x->span < y->span ? -1 : 1;
    return x->net - y->net;
}

static rank rank_net(const search *s, int net) {
    const netdef *d = &s->nets->v[net];
    rank k = { net, 0, 0 };
    for (int i = 0; i < d->n_pads; i++) {
        ki_hole p = d->pads[i];
        k.boxed += 4;
        for (int e = 0; e < 4; e++) {
            ki_hole q = { p.row + DR[e], p.col + DC[e] };
            if (ki_board_in_bounds(s->b, q.row, q.col) && !s->obstacle[hole_id(s->b, q)]) k.boxed--;
        }
        int near = 0;
        for (int j = 0; j < d->n_pads; j++) {
            int dist = abs(p.row - d->pads[j].row) + abs(p.col - d->pads[j].col);
            if (dist && (!near || dist < near)) near = dist;
        }
        k.span += near;
    }
    return k;
}

/* ── All nets ── */

static int by_name(const void *a, const void *b) {
    return strcmp(*(const char *const *)a, *(const char *const *)b);
}

static void fail_nets(ki_routing *out, const ki_nets *nets, const bool *failed) {
    const char **names = ki__alloc((size_t)nets->n, sizeof *names);
    int n = 0;
    size_t len = 1;
    for (int i = 0; i < nets->n; i++)
        if (failed[i]) { names[n++] = nets->v[i].name; len += strlen(nets->v[i].name) + 2; }
    qsort(names, (size_t)n, sizeof *names, by_name);
    char *list = ki__alloc(len, 1);
    size_t at = 0;
    for (int i = 0; i < n; i++)
        at += (size_t)snprintf(list + at, len - at, "%s%s", i ? ", " : "", names[i]);
    ki__fail(out, "Could not route net(s): %s", list);
    free(list); free(names);
}

void ki__route_copper(ki_routing *out, const ki_project *p, const ki_nets *nets,
                      const ki_route_options *o) {
    const ki_board *b = p->board;
    int holes = b->rows * b->cols, nodes = holes * o->num_layers;
    size_t H = (size_t)holes, N = (size_t)nodes;
    search s = {
        .out = out, .b = b, .nets = nets, .o = o, .holes = holes, .layers = o->num_layers,
        .obstacle = ki__alloc(H, 1), .own = ki__alloc(H, 1), .tree = ki__alloc(H, 1),
        .surcharge = ki__alloc(N, sizeof(double)), .dist = ki__alloc(H, sizeof(int)),
        .g = ki__alloc(N * DIRS, sizeof(double)), .from = ki__alloc(N * DIRS, sizeof(int)),
        .path = ki__alloc(N * DIRS, sizeof(int)),
    };
    for (int c = 0; c < p->n_comps; c++)
        for (int i = 0; i < p->comps[c].n; i++)
            s.obstacle[hole_id(b, ki__pin(&p->comps[c], i))] = 1;
    for (int w = 0; w < p->n_wires; w++)
        for (int i = 0; i < p->wires[w].n; i++)
            s.obstacle[hole_id(b, p->wires[w].path[i])] = 1;

    rank *order = ki__alloc((size_t)nets->n, sizeof *order);
    int n = 0;
    for (int i = 0; i < nets->n; i++)
        if (nets->v[i].n_pads >= 2) order[n++] = rank_net(&s, i);
    if (n) qsort(order, (size_t)n, sizeof *order, by_rank);
    for (int i = 0; i < n; i++) ki__emit(out, KI_NET_STARTED, 0, order[i].net, NULL);

    route *routes = ki__alloc((size_t)nets->n, sizeof *routes);
    bool *failed = ki__alloc((size_t)nets->n, sizeof *failed);
    double *history = ki__alloc(N, sizeof *history);
    int *users = ki__alloc(N, sizeof *users);
    unsigned char *shorted = ki__alloc(N, 1);
    double pfac = o->pfac0;
    int n_failed = 0, contested = 0;

    for (int it = 0; it < o->max_iterations; it++) {
        ki__emit(out, KI_ITERATION_STARTED, it, -1, NULL);
        for (int i = 0; i < n; i++) {
            int net = order[i].net;
            route old = routes[net];
            for (int k = 0; k < old.n_nodes; k++) users[old.nodes[k]]--;
            for (int k = 0; k < nodes; k++) s.surcharge[k] = pfac * users[k] + history[k];

            route r = route_net(&s, net);
            n_failed += (int)!r.routed - (int)failed[net];
            failed[net] = !r.routed;
            if (!r.routed) {
                drop(&r);
                if (!old.routed) ki__emit(out, KI_NET_FAILED, it, net, NULL);
                drop(&old);
                routes[net] = r;
                continue;
            }
            for (int k = 0; k < r.n_nodes; k++) users[r.nodes[k]]++;
            if (it == 0) {
                for (int k = 0; k < r.n_wires; k++) ki__emit(out, KI_WIRE_ADDED, it, net, &r.wires[k]);
            } else if (!old.routed || !same_wires(&old, &r)) {
                for (int k = 0; k < old.n_wires; k++) ki__emit(out, KI_WIRE_RIPPED, it, net, &old.wires[k]);
                for (int k = 0; k < r.n_wires; k++) ki__emit(out, KI_WIRE_REROUTED, it, net, &r.wires[k]);
            }
            drop(&old);
            routes[net] = r;
        }

        /* A shared hole is a wanted junction only if it is a pad of every net
         * that meets there; otherwise it is a short. */
        memset(shorted, 0, N);
        contested = 0;
        for (int i = 0; i < n; i++) {
            const netdef *d = &nets->v[order[i].net];
            const route *r = &routes[order[i].net];
            memset(s.own, 0, H);
            for (int k = 0; k < d->n_pads; k++) s.own[hole_id(b, d->pads[k])] = 1;
            for (int k = 0; k < r->n_nodes; k++) {
                int node = r->nodes[k];
                if (users[node] > 1 && !s.own[node % holes] && !shorted[node]) {
                    shorted[node] = 1;
                    contested++;
                }
            }
        }
        if (!contested && !n_failed) break;
        for (int k = 0; k < nodes; k++) if (shorted[k]) history[k] += o->history_inc;
        pfac *= o->pfac_mult;
    }

    if (n_failed) {
        fail_nets(out, nets, failed);
    } else if (contested) {
        ki__fail(out, "Could not resolve wire crossings on a single layer "
                      "(%d contested holes); needs a jumper layer", contested);
    } else {
        for (int i = 0; i < n; i++) ki__emit(out, KI_NET_ROUTED, 0, order[i].net, NULL);
        for (int i = 0; i < n; i++)
            for (int k = 0; k < routes[order[i].net].n_wires; k++)
                ki__push_wire(out, routes[order[i].net].wires[k]);
    }
    for (int i = 0; i < nets->n; i++) drop(&routes[i]);
    free(routes); free(failed); free(history); free(users); free(shorted); free(order);
    free(s.obstacle); free(s.own); free(s.tree); free(s.surcharge); free(s.dist);
    free(s.g); free(s.from); free(s.heap); free(s.path);
}
