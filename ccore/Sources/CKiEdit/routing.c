/* Routing results and the entry point shared by both routers. */
#include "internal.h"
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

void ki_route_options_init(ki_route_options *o) {
    *o = (ki_route_options){
        .layer = KI_LAYER_BACK, .num_layers = 2, .max_iterations = 40,
        .bend_penalty = 2.0, .via_penalty = 6.0,
        .pfac0 = 1.0, .pfac_mult = 2.0, .history_inc = 2.0,
        .diagonal = 1.5, .crossing = 3.0, .covers = 3.0, .over_part = 2.0,
        .over_ic = 15.0, .under_part = 30.0, .off_rail = 6.0, .max_passes = 8,
    };
}

void ki__fail(ki_routing *r, const char *fmt, ...) {
    va_list a, b;
    va_start(a, fmt);
    va_copy(b, a);
    int n = vsnprintf(NULL, 0, fmt, a);
    free(r->message);
    r->message = ki__alloc((size_t)n + 1, 1);
    vsnprintf(r->message, (size_t)n + 1, fmt, b);
    va_end(b);
    va_end(a);
    r->status = KI_ERR_UNROUTABLE;
}

void ki__emit(ki_routing *r, int kind, int iteration, int net, const ki_wire *w) {
    ki_event e = { kind, iteration, net, w ? *w : (ki_wire){ net, 0, 0, NULL } };
    r->events = ki__grow(r->events, r->n_events, sizeof *r->events);
    r->events[r->n_events++] = e;
}

ki_wire ki__wire(ki_routing *r, int net, int layer, const ki_hole *path, int n) {
    block *b = ki__alloc(1, sizeof *b + (size_t)n * sizeof *path);
    b->next = r->blocks;
    r->blocks = b;
    ki_hole *copy = (ki_hole *)(b + 1);
    memcpy(copy, path, (size_t)n * sizeof *path);
    return (ki_wire){ net, layer, n, copy };
}

void ki__push_wire(ki_routing *r, ki_wire w) {
    r->wires = ki__grow(r->wires, r->n_wires, sizeof *r->wires);
    r->wires[r->n_wires++] = w;
}

ki_routing *ki_route(const ki_project *p, const ki_nets *s, const ki_route_options *opt) {
    ki_route_options def;
    ki_route_options_init(&def);
    const ki_route_options *o = opt ? opt : &def;
    ki_routing *r = ki__alloc(1, sizeof *r);
    if (o->layer < 0 || o->layer > 1 || o->num_layers < 1 || o->num_layers > 2
        || o->max_iterations < 1 || o->max_passes < 0
        || !(o->bend_penalty >= 0 && o->via_penalty >= 0 && o->pfac0 >= 0
             && o->pfac_mult >= 0 && o->history_inc >= 0)) {
        ki__fail(r, "invalid routing options");
        r->status = KI_ERR_ARG;
        return r;
    }
    for (int i = 0; i < s->n; i++)
        for (int k = 0; k < s->v[i].n_pads; k++) {
            ki_hole h = s->v[i].pads[k];
            if (ki_board_in_bounds(p->board, h.row, h.col)) continue;
            ki__fail(r, "Net '%s': pad (%d, %d) is outside the board", s->v[i].name, h.row, h.col);
            r->status = KI_ERR_BOUNDS;
            return r;
        }
    if (ki_board_has_strips(p->board)) ki__route_bridges(r, p, s, o);
    else ki__route_copper(r, p, s, o);
    if (r->status == KI_OK) ki__emit(r, KI_ROUTE_COMPLETE, 0, -1, NULL);
    return r;
}

void ki_routing_free(ki_routing *r) {
    if (!r) return;
    for (block *b = r->blocks, *next; b; b = next) { next = b->next; free(b); }
    free(r->message); free(r->wires); free(r->events); free(r);
}

int ki_routing_status(const ki_routing *r) { return r->status; }
const char *ki_routing_message(const ki_routing *r) { return r->message ? r->message : ""; }
int ki_routing_wire_count(const ki_routing *r) { return r->n_wires; }
int ki_routing_event_count(const ki_routing *r) { return r->n_events; }
ki_wire ki_routing_wire(const ki_routing *r, int i) {
    return i < 0 || i >= r->n_wires ? (ki_wire){ -1, 0, 0, NULL } : r->wires[i];
}
ki_event ki_routing_event(const ki_routing *r, int i) {
    return i < 0 || i >= r->n_events ? (ki_event){ -1, 0, -1, { -1, 0, 0, NULL } } : r->events[i];
}
