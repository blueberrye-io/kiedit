/* Simulated annealing of component positions on half-perimeter wire length.
 *
 * The random generator is MT19937 used the way CPython's random module does,
 * so a seed gives the same placement here and in the Python prototype. */
#include "internal.h"
#include <math.h>
#include <stdlib.h>

typedef struct { uint32_t mt[624]; int i; } rng;

static void rng_init(rng *r, uint32_t s) {
    r->mt[0] = s;
    for (int i = 1; i < 624; i++)
        r->mt[i] = 1812433253u * (r->mt[i - 1] ^ (r->mt[i - 1] >> 30)) + (uint32_t)i;
    r->i = 624;
}

static void rng_seed(rng *r, uint64_t seed) {
    uint32_t key[2] = { (uint32_t)seed, (uint32_t)(seed >> 32) };
    int len = key[1] ? 2 : 1, i = 1, j = 0;
    rng_init(r, 19650218u);
    for (int k = 624; k; k--) {
        r->mt[i] = (r->mt[i] ^ ((r->mt[i - 1] ^ (r->mt[i - 1] >> 30)) * 1664525u)) + key[j] + (uint32_t)j;
        if (++i >= 624) { r->mt[0] = r->mt[623]; i = 1; }
        if (++j >= len) j = 0;
    }
    for (int k = 623; k; k--) {
        r->mt[i] = (r->mt[i] ^ ((r->mt[i - 1] ^ (r->mt[i - 1] >> 30)) * 1566083941u)) - (uint32_t)i;
        if (++i >= 624) { r->mt[0] = r->mt[623]; i = 1; }
    }
    r->mt[0] = 0x80000000u;
}

static uint32_t rng_u32(rng *r) {
    if (r->i >= 624) {
        for (int k = 0; k < 624; k++) {
            uint32_t y = (r->mt[k] & 0x80000000u) | (r->mt[(k + 1) % 624] & 0x7fffffffu);
            r->mt[k] = r->mt[(k + 397) % 624] ^ (y >> 1) ^ (y & 1 ? 0x9908b0dfu : 0u);
        }
        r->i = 0;
    }
    uint32_t y = r->mt[r->i++];
    y ^= y >> 11;
    y ^= (y << 7) & 0x9d2c5680u;
    y ^= (y << 15) & 0xefc60000u;
    return y ^ (y >> 18);
}

static double rng_unit(rng *r) {
    uint32_t a = rng_u32(r) >> 5, b = rng_u32(r) >> 6;
    return (a * 67108864.0 + b) / 9007199254740992.0;
}

static int rng_below(rng *r, int n) {
    int bits = 0;
    while (n >> bits) bits++;
    uint32_t v;
    do v = rng_u32(r) >> (32 - bits); while (v >= (uint32_t)n);
    return (int)v;
}

/* ── Cost ── */

static double net_hpwl(const ki_project *p, const netdef *n) {
    if (n->n_pins + n->n_pads < 2) return 0.0;
    int r0 = INT32_MAX, r1 = INT32_MIN, c0 = INT32_MAX, c1 = INT32_MIN;
    for (int i = 0; i < n->n_pins + n->n_pads; i++) {
        ki_hole h = i < n->n_pins ? ki__pin(&p->comps[n->pins[i].comp], n->pins[i].pin)
                                  : n->pads[i - n->n_pins];
        if (h.row < r0) r0 = h.row;
        if (h.row > r1) r1 = h.row;
        if (h.col < c0) c0 = h.col;
        if (h.col > c1) c1 = h.col;
    }
    return (double)(r1 - r0) + (double)(c1 - c0);
}

static bool nets_ok(const ki_project *p, const ki_nets *s) {
    for (int i = 0; i < s->n; i++) {
        for (int k = 0; k < s->v[i].n_pins; k++) {
            pinref q = s->v[i].pins[k];
            if (q.comp >= p->n_comps || q.pin >= p->comps[q.comp].n) return false;
        }
        for (int k = 0; k < s->v[i].n_pads; k++)
            if (!ki_board_in_bounds(p->board, s->v[i].pads[k].row, s->v[i].pads[k].col)) return false;
    }
    return true;
}

static double sum(const double *v, int n) {
    double t = 0.0;
    for (int i = 0; i < n; i++) t += v[i];
    return t;
}

double ki_hpwl(const ki_project *p, const ki_nets *s) {
    if (!nets_ok(p, s)) return KI_ERR_ARG;
    double t = 0.0;
    for (int i = 0; i < s->n; i++) t += net_hpwl(p, &s->v[i]);
    return t;
}

/* ── Moves ── */

typedef struct { const ki_board *b; int *owner; int me; } floorplan;    /* owner: comp + 1 */

static bool may_cover(void *ctx, ki_hole h) {
    floorplan *f = ctx;
    if (!ki_board_in_bounds(f->b, h.row, h.col) || !ki_board_is_free(f->b, h.row, h.col)) return false;
    int o = f->owner[hole_id(f->b, h)];
    return !o || o == f->me;
}
static bool cover(void *ctx, ki_hole h) {
    floorplan *f = ctx;
    f->owner[hole_id(f->b, h)] = f->me;
    return true;
}
static bool uncover(void *ctx, ki_hole h) {
    floorplan *f = ctx;
    f->owner[hole_id(f->b, h)] = 0;
    return true;
}
static void move(floorplan *f, component *c, int row, int col, int turns) {
    ki__body(c, c->row, c->col, c->turns, uncover, f);
    c->row = row; c->col = col; c->turns = turns;
    ki__body(c, row, col, turns, cover, f);
}

void ki_place_options_init(ki_place_options *o) { *o = (ki_place_options){ .epochs = 80 }; }

double ki_place(ki_project *p, const ki_nets *s, const ki_place_options *opt) {
    ki_place_options def;
    ki_place_options_init(&def);
    const ki_place_options *o = opt ? opt : &def;
    if (!nets_ok(p, s) || o->epochs < 0 || o->moves_per_epoch < 0) return KI_ERR_ARG;

    /* Nets of each component, every net once. */
    int **nets = ki__alloc((size_t)p->n_comps, sizeof *nets);
    int *n_nets = ki__alloc((size_t)p->n_comps, sizeof *n_nets);
    int *movable = ki__alloc((size_t)p->n_comps, sizeof *movable), n_mov = 0;
    for (int i = 0; i < s->n; i++)
        for (int k = 0; k < s->v[i].n_pins; k++) {
            int c = s->v[i].pins[k].comp;
            if (n_nets[c] && nets[c][n_nets[c] - 1] == i) continue;
            nets[c] = ki__grow(nets[c], n_nets[c], sizeof **nets);
            nets[c][n_nets[c]++] = i;
        }
    for (int c = 0; c < p->n_comps; c++)
        if (n_nets[c] && !(o->fixed && o->fixed[c])) movable[n_mov++] = c;

    floorplan f = { p->board, ki__alloc((size_t)(p->board->rows * p->board->cols), sizeof(int)), 0 };
    for (int c = 0; c < p->n_comps; c++) {
        f.me = c + 1;
        ki__body(&p->comps[c], p->comps[c].row, p->comps[c].col, p->comps[c].turns, cover, &f);
    }
    double *cost = ki__alloc((size_t)s->n, sizeof *cost), *fresh = ki__alloc((size_t)s->n, sizeof *fresh);
    for (int i = 0; i < s->n; i++) cost[i] = net_hpwl(p, &s->v[i]);
    double total = sum(cost, s->n);

    if (o->callback) o->callback(o->context, -1, total);
    if (n_mov && total > 0) {
        rng r;
        rng_seed(&r, o->seed);
        int moves = o->moves_per_epoch ? o->moves_per_epoch : (12 * n_mov > 30 ? 12 * n_mov : 30);
        double temp = fmax(1.0, total / s->n);
        double cooling = pow(0.05 / temp, 1.0 / (o->epochs > 1 ? o->epochs : 1));
        for (int epoch = 0; epoch < o->epochs; epoch++) {
            for (int m = 0; m < moves; m++) {
                int id = movable[rng_below(&r, n_mov)];
                component *c = &p->comps[id];
                int row = c->row, col = c->col, turns = c->turns;
                int nr = row, nc = col, nt = turns;
                double kind = rng_unit(&r);
                if (kind < 0.6) {                       /* shift a little */
                    nr += rng_below(&r, 7) - 3;
                    nc += rng_below(&r, 7) - 3;
                } else if (kind < 0.8) {                /* turn */
                    nt = rng_below(&r, 3);
                    if (nt >= turns) nt++;
                } else {                                /* jump anywhere */
                    nr = rng_below(&r, p->board->rows);
                    nc = rng_below(&r, p->board->cols);
                    nt = rng_below(&r, 4);
                }
                f.me = id + 1;
                if ((nr == row && nc == col && nt == turns) || !ki__body(c, nr, nc, nt, may_cover, &f))
                    continue;
                move(&f, c, nr, nc, nt);
                double delta = 0.0;
                for (int i = 0; i < n_nets[id]; i++) {
                    fresh[i] = net_hpwl(p, &s->v[nets[id][i]]);
                    delta += fresh[i] - cost[nets[id][i]];
                }
                if (delta <= 0 || rng_unit(&r) < exp(-delta / temp))
                    for (int i = 0; i < n_nets[id]; i++) cost[nets[id][i]] = fresh[i];
                else
                    move(&f, c, row, col, turns);
            }
            if (o->callback) o->callback(o->context, epoch, sum(cost, s->n));
            temp *= cooling;
        }
        total = sum(cost, s->n);
        if (o->callback) o->callback(o->context, o->epochs, total);
    }
    for (int c = 0; c < p->n_comps; c++) free(nets[c]);
    free(nets); free(n_nets); free(movable); free(f.owner); free(cost); free(fresh);
    return total;
}
