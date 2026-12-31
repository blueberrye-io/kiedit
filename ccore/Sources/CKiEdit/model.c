/* Board, project and net containers. */
#include "internal.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void *ki__alloc(size_t n, size_t size) {
    void *p = calloc(n ? n : 1, size);
    if (!p) { fputs("kiedit: out of memory\n", stderr); abort(); }
    return p;
}

void *ki__grow(void *p, int n, size_t size) {
    if (n & (n - 1)) return p;              /* capacity is the next power of two */
    p = realloc(p, (n ? 2 * (size_t)n : 1) * size);
    if (!p) { fputs("kiedit: out of memory\n", stderr); abort(); }
    return p;
}

char *ki__strdup(const char *s) {
    size_t n = strlen(s) + 1;
    return memcpy(ki__alloc(n, 1), s, n);
}

int ki_version(void) { return KI_VERSION; }

/* ── Board ── */

ki_board *ki_board_create(int rows, int cols, double pitch) {
    if (rows < 1 || cols < 1 || rows > KI_MAX_HOLES / cols || !(pitch > 0) || isinf(pitch))
        return NULL;
    ki_board *b = ki__alloc(1, sizeof *b);
    *b = (ki_board){ .rows = rows, .cols = cols, .pitch = pitch, .channel = -1 };
    b->row_kind = ki__alloc((size_t)rows, sizeof *b->row_kind);
    for (int r = 0; r < rows; r++) b->row_kind[r] = ROW_SINGLE;
    return b;
}

ki_board *ki_board_breadboard(int cols, bool rails) {
    int top = rails ? 2 : 0;
    ki_board *b = ki_board_create(rails ? 14 : 10, cols, 2.54);
    if (!b) return NULL;
    ki_board_set_channel(b, top + 4, 5.08);
    if (rails) {
        ki_board_add_gap(b, 1, 2.54);
        ki_board_add_gap(b, 11, 2.54);
        ki_board_add_strip_group(b, (int32_t[]){ 2, 3, 4, 5, 6 }, 5);
        ki_board_add_strip_group(b, (int32_t[]){ 7, 8, 9, 10, 11 }, 5);
        const int bus[] = { 0, 1, 12, 13 };
        for (int i = 0; i < 4; i++) ki_board_add_bus_row(b, bus[i]);
    }
    return b;
}

void ki_board_free(ki_board *b) {
    if (!b) return;
    free(b->gaps); free(b->zones); free(b->row_kind); free(b);
}

static bool row_ok(const ki_board *b, int r) { return r >= 0 && r < b->rows; }

int ki_board_set_channel(ki_board *b, int after, double mm) {
    if (!row_ok(b, after)) return KI_ERR_BOUNDS;
    b->channel = after;
    b->channel_mm = mm;
    return KI_OK;
}

int ki_board_add_gap(ki_board *b, int after, double mm) {
    if (!row_ok(b, after)) return KI_ERR_BOUNDS;
    b->gaps = ki__grow(b->gaps, b->n_gaps, sizeof *b->gaps);
    b->gaps[b->n_gaps++] = (gap){ after, mm };
    return KI_OK;
}

int ki_board_add_strip_group(ki_board *b, const int32_t *rows, int n) {
    if (n < 1 || !rows) return KI_ERR_ARG;
    int first = b->rows;
    for (int i = 0; i < n; i++) {
        if (!row_ok(b, rows[i])) return KI_ERR_BOUNDS;
        if (b->row_kind[rows[i]] != ROW_SINGLE) return KI_ERR_ARG;
        if (rows[i] < first) first = rows[i];
    }
    for (int i = 0; i < n; i++) b->row_kind[rows[i]] = first;
    b->has_groups = true;
    return KI_OK;
}

int ki_board_add_bus_row(ki_board *b, int row) {
    if (!row_ok(b, row)) return KI_ERR_BOUNDS;
    if (b->row_kind[row] >= 0) return KI_ERR_ARG;
    b->row_kind[row] = ROW_BUS;
    b->has_bus = true;
    return KI_OK;
}

int ki_board_add_zone(ki_board *b, bool fixed, int row, int col, int rows, int cols) {
    b->zones = ki__grow(b->zones, b->n_zones, sizeof *b->zones);
    b->zones[b->n_zones] = (zone){ fixed, row, col, rows, cols };
    return b->n_zones++;
}

int ki_board_rows(const ki_board *b) { return b->rows; }
int ki_board_cols(const ki_board *b) { return b->cols; }

bool ki_board_has_strips(const ki_board *b) {
    return b->channel >= 0 || b->has_groups || b->has_bus;
}

bool ki_board_in_bounds(const ki_board *b, int r, int c) {
    return r >= 0 && r < b->rows && c >= 0 && c < b->cols;
}

bool ki_board_is_free(const ki_board *b, int r, int c) {
    for (int i = 0; i < b->n_zones; i++) {
        const zone *z = &b->zones[i];
        if (r >= z->row && r < z->row + z->rows && c >= z->col && c < z->col + z->cols)
            return !z->fixed;
    }
    return true;
}

int ki__strip(const ki_board *b, int id) {
    int r = id / b->cols, c = id % b->cols, kind = b->row_kind[r];
    if (kind == ROW_BUS) return r * b->cols;
    if (kind >= 0) return kind * b->cols + c;
    if (b->has_groups || b->channel < 0) return id;
    /* Plain breadboard: the channel alone splits each column in two. */
    int first = r <= b->channel ? 0 : b->channel + 1;
    while (b->row_kind[first] == ROW_BUS) first++;
    return first * b->cols + c;
}

bool ki_board_same_strip(const ki_board *b, ki_hole p, ki_hole q) {
    return ki_board_in_bounds(b, p.row, p.col) && ki_board_in_bounds(b, q.row, q.col)
        && ki__strip(b, hole_id(b, p)) == ki__strip(b, hole_id(b, q));
}

void ki_board_pad_mm(const ki_board *b, int row, int col, double *x, double *y) {
    double extra = 0.0;
    if (b->channel >= 0 && row > b->channel) extra += b->channel_mm;
    for (int i = 0; i < b->n_gaps; i++)
        if (row > b->gaps[i].after) extra += b->gaps[i].mm;
    *x = col * b->pitch;
    *y = row * b->pitch + extra;
}

/* ── Project ── */

ki_project *ki_project_create(const ki_board *b) {
    if (!b) return NULL;
    ki_project *p = ki__alloc(1, sizeof *p);
    p->board = b;
    return p;
}

void ki_project_free(ki_project *p) {
    if (!p) return;
    for (int i = 0; i < p->n_comps; i++) {
        for (int k = 0; k < p->comps[i].n; k++) free(p->comps[i].info[k].name);
        free(p->comps[i].pins); free(p->comps[i].info); free(p->comps[i].ref);
    }
    for (int i = 0; i < p->n_wires; i++) free(p->wires[i].path);
    for (int i = 0; i < p->n_names; i++) free(p->names[i]);
    free(p->comps); free(p->wires); free(p->names); free(p);
}

ki_hole ki__rotate(ki_hole h, int turns) {
    switch (turns) {
    case 1: return (ki_hole){ -h.col, h.row };
    case 2: return (ki_hole){ -h.row, -h.col };
    case 3: return (ki_hole){ h.col, -h.row };
    default: return h;
    }
}

ki_hole ki__pin(const component *c, int pin) {
    ki_hole o = ki__rotate(c->pins[pin], c->turns);
    return (ki_hole){ c->row + o.row, c->col + o.col };
}

/* Three or more pins: their bounding box, since the package sits on the holes
 * in between.  Two pins: the line between them; a diagonal part covers only
 * its two lead holes. */
bool ki__body(const component *c, int row, int col, int turns,
              bool (*visit)(void *, ki_hole), void *ctx) {
    if (!c->n) return true;
    ki_hole lo = ki__rotate(c->pins[0], turns), hi = lo;
    for (int i = 1; i < c->n; i++) {
        ki_hole o = ki__rotate(c->pins[i], turns);
        if (o.row < lo.row) lo.row = o.row;
        if (o.col < lo.col) lo.col = o.col;
        if (o.row > hi.row) hi.row = o.row;
        if (o.col > hi.col) hi.col = o.col;
    }
    if (c->n == 2 && lo.row != hi.row && lo.col != hi.col) {
        for (int i = 0; i < 2; i++) {
            ki_hole o = ki__rotate(c->pins[i], turns);
            if (!visit(ctx, (ki_hole){ row + o.row, col + o.col })) return false;
        }
        return true;
    }
    for (int r = lo.row; r <= hi.row; r++)
        for (int k = lo.col; k <= hi.col; k++)
            if (!visit(ctx, (ki_hole){ row + r, col + k })) return false;
    return true;
}

static bool inside(void *board, ki_hole h) {
    return ki_board_in_bounds(board, h.row, h.col);
}

static bool far(int v) { return v < -KI_MAX_HOLES || v > KI_MAX_HOLES; }

int ki_project_add_component(ki_project *p, const ki_hole *pins, int n,
                             int row, int col, int turns) {
    if (n < 0 || (n && !pins) || turns < 0 || turns > 3) return KI_ERR_ARG;
    for (int i = 0; i < n; i++)             /* keeps all later sums in range */
        if (far(pins[i].row) || far(pins[i].col)) return KI_ERR_BOUNDS;
    if (far(row) || far(col)) return KI_ERR_BOUNDS;
    component c = { .pins = (ki_hole *)pins, .n = n, .row = row, .col = col, .turns = turns };
    if (!ki__body(&c, row, col, turns, inside, (void *)p->board)) return KI_ERR_BOUNDS;
    c.pins = ki__alloc((size_t)n, sizeof *c.pins);
    if (n) memcpy(c.pins, pins, (size_t)n * sizeof *pins);
    c.info = ki__alloc((size_t)n, sizeof *c.info);
    for (int i = 0; i < n; i++) c.info[i].no_connect = true;
    p->comps = ki__grow(p->comps, p->n_comps, sizeof *p->comps);
    p->comps[p->n_comps] = c;
    return p->n_comps++;
}

int ki_project_add_wire(ki_project *p, const char *net, int layer,
                        const ki_hole *path, int n) {
    if (!net || n < 0 || (n && !path) || layer < 0 || layer > 1) return KI_ERR_ARG;
    for (int i = 0; i < n; i++)
        if (!ki_board_in_bounds(p->board, path[i].row, path[i].col)) return KI_ERR_BOUNDS;
    int name = 0;
    while (name < p->n_names && strcmp(p->names[name], net)) name++;
    if (name == p->n_names) {
        p->names = ki__grow(p->names, p->n_names, sizeof *p->names);
        p->names[p->n_names++] = ki__strdup(net);
    }
    pwire w = { name, layer, n, ki__alloc((size_t)n, sizeof *path) };
    if (n) memcpy(w.path, path, (size_t)n * sizeof *path);
    p->wires = ki__grow(p->wires, p->n_wires, sizeof *p->wires);
    p->wires[p->n_wires] = w;
    return p->n_wires++;
}

int ki_project_component_count(const ki_project *p) { return p->n_comps; }

int ki_project_component_position(const ki_project *p, int i, ki_hole *origin, int *turns) {
    if (i < 0 || i >= p->n_comps) return KI_ERR_ARG;
    if (origin) *origin = (ki_hole){ p->comps[i].row, p->comps[i].col };
    if (turns) *turns = p->comps[i].turns;
    return KI_OK;
}

int ki_project_pin(const ki_project *p, int i, int pin, ki_hole *out) {
    if (i < 0 || i >= p->n_comps || pin < 0 || pin >= p->comps[i].n || !out) return KI_ERR_ARG;
    *out = ki__pin(&p->comps[i], pin);
    return KI_OK;
}

typedef struct { ki_hole *out; int max, n; } collector;
static bool collect(void *ctx, ki_hole h) {
    collector *c = ctx;
    if (c->n < c->max) c->out[c->n] = h;
    c->n++;
    return true;
}

int ki_project_body(const ki_project *p, int i, ki_hole *out, int max) {
    if (i < 0 || i >= p->n_comps) return KI_ERR_ARG;
    collector c = { out, out ? max : 0, 0 };
    const component *k = &p->comps[i];
    ki__body(k, k->row, k->col, k->turns, collect, &c);
    return c.n;
}

/* ── Does a part fit? ── */

typedef struct { const ki_board *b; const int *owner; int other; ki_hole where; } clash;
static bool no_clash(void *ctx, ki_hole h) {
    clash *c = ctx;
    int o = c->owner[hole_id(c->b, h)];
    /* Report the earliest part, there the lowest hole. */
    if (o && (c->other < 0 || o - 1 < c->other
              || (o - 1 == c->other && hole_id(c->b, h) < hole_id(c->b, c->where)))) {
        c->other = o - 1;
        c->where = h;
    }
    return true;
}
typedef struct { const ki_board *b; int *owner; int me; } claims;
static bool claim(void *ctx, ki_hole h) {
    claims *c = ctx;
    int *o = &c->owner[hole_id(c->b, h)];
    if (!*o) *o = c->me;
    return true;
}

int ki_project_fit(const ki_project *p, const ki_hole *pins, int n, int row, int col,
                   int turns, int skip, ki_hole *where, int *other) {
    if (n < 0 || (n && !pins) || turns < 0 || turns > 3) return KI_ERR_ARG;
    const ki_board *b = p->board;
    if (where) *where = (ki_hole){ -1, -1 };
    if (other) *other = -1;
    if (far(row) || far(col)) return KI_OUTSIDE;
    for (int i = 0; i < n; i++) {
        if (far(pins[i].row) || far(pins[i].col)) return KI_OUTSIDE;
        ki_hole o = ki__rotate(pins[i], turns), h = { row + o.row, col + o.col };
        int bad = !ki_board_in_bounds(b, h.row, h.col) ? KI_OUTSIDE
                : !ki_board_is_free(b, h.row, h.col) ? KI_FIXED_ZONE : KI_FITS;
        if (bad) { if (where) *where = h; return bad; }
    }
    claims k = { b, ki__alloc((size_t)(b->rows * b->cols), sizeof(int)), 0 };
    for (int i = 0; i < p->n_comps; i++) {
        const component *c = &p->comps[i];
        k.me = i + 1;
        if (i != skip) ki__body(c, c->row, c->col, c->turns, claim, &k);
    }
    clash c = { b, k.owner, -1, { -1, -1 } };
    component part = { .pins = (ki_hole *)pins, .n = n };
    ki__body(&part, row, col, turns, no_clash, &c);
    free(k.owner);
    if (where) *where = c.where;
    if (other) *other = c.other;
    return c.other < 0 ? KI_FITS : KI_OVERLAPS;
}

int ki_project_describe(ki_project *p, int comp, const char *ref, bool is_ic) {
    if (comp < 0 || comp >= p->n_comps || !ref) return KI_ERR_ARG;
    free(p->comps[comp].ref);
    p->comps[comp].ref = ki__strdup(ref);
    p->comps[comp].is_ic = is_ic;
    return KI_OK;
}

int ki_project_describe_pin(ki_project *p, int comp, int pin, const char *name, bool no_connect) {
    if (comp < 0 || comp >= p->n_comps || pin < 0 || pin >= p->comps[comp].n || !name) return KI_ERR_ARG;
    pininfo *i = &p->comps[comp].info[pin];
    free(i->name);
    *i = (pininfo){ ki__strdup(name), no_connect };
    return KI_OK;
}

/* ── Nets ── */

ki_nets *ki_nets_create(void) { return ki__alloc(1, sizeof(ki_nets)); }

void ki_nets_free(ki_nets *s) {
    if (!s) return;
    for (int i = 0; i < s->n; i++) { free(s->v[i].name); free(s->v[i].pads); free(s->v[i].pins); }
    free(s->v); free(s);
}

int ki_nets_add(ki_nets *s, const char *name) {
    if (!name) return KI_ERR_ARG;
    s->v = ki__grow(s->v, s->n, sizeof *s->v);
    s->v[s->n] = (netdef){ .name = ki__strdup(name) };
    return s->n++;
}

int ki_nets_add_pad(ki_nets *s, int net, int row, int col) {
    if (net < 0 || net >= s->n) return KI_ERR_ARG;
    netdef *d = &s->v[net];
    d->pads = ki__grow(d->pads, d->n_pads, sizeof *d->pads);
    d->pads[d->n_pads++] = (ki_hole){ row, col };
    return KI_OK;
}

int ki_nets_add_pin(ki_nets *s, int net, int comp, int pin) {
    if (net < 0 || net >= s->n || comp < 0 || pin < 0) return KI_ERR_ARG;
    netdef *d = &s->v[net];
    d->pins = ki__grow(d->pins, d->n_pins, sizeof *d->pins);
    d->pins[d->n_pins++] = (pinref){ comp, pin };
    return KI_OK;
}
