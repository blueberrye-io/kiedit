#ifndef KI_INTERNAL_H
#define KI_INTERNAL_H

#include "kiedit.h"
#include <stddef.h>

/* Fused multiply-add would change results between CPUs. */
#pragma STDC FP_CONTRACT OFF

#define KI_EPS 1e-9
#define ROW_SINGLE (-1)
#define ROW_BUS (-2)

typedef struct { int fixed, row, col, rows, cols; } zone;
typedef struct { int after; double mm; } gap;

struct ki_board {
    int rows, cols;
    double pitch;
    int channel;                /* row above the DIP channel, or -1 */
    double channel_mm;
    gap *gaps; int n_gaps;
    zone *zones; int n_zones;
    int *row_kind;              /* ROW_SINGLE, ROW_BUS or first row of its group */
    bool has_groups, has_bus;
};

typedef struct { char *name; bool no_connect; } pininfo;
typedef struct {
    ki_hole *pins; int n; int row, col, turns;
    char *ref; bool is_ic; pininfo *info;       /* rule check only */
} component;
typedef struct { int name, layer, n; ki_hole *path; } pwire;

struct ki_project {
    const ki_board *board;
    component *comps; int n_comps;
    pwire *wires; int n_wires;
    char **names; int n_names;
};

typedef struct { int comp, pin; } pinref;
typedef struct {
    char *name;
    ki_hole *pads; int n_pads;
    pinref *pins; int n_pins;
} netdef;
struct ki_nets { netdef *v; int n; };

typedef struct block { struct block *next; } block;
struct ki_routing {
    int status;
    char *message;
    ki_wire *wires; int n_wires;
    ki_event *events; int n_events;
    block *blocks;              /* memory of all paths */
};

void *ki__alloc(size_t n, size_t size);             /* zeroed, never NULL */
void *ki__grow(void *p, int n, size_t size);        /* room for element n */
char *ki__strdup(const char *);

static inline int hole_id(const ki_board *b, ki_hole h) { return h.row * b->cols + h.col; }
static inline ki_hole id_hole(const ki_board *b, int id) {
    return (ki_hole){ id / b->cols, id % b->cols };
}
/* Lowest hole of the strip: two holes are joined iff these are equal. */
int ki__strip(const ki_board *, int id);
ki_hole ki__rotate(ki_hole, int turns);
ki_hole ki__pin(const component *, int pin);
/* Calls visit for each hole below the body until it returns false. */
bool ki__body(const component *, int row, int col, int turns,
              bool (*visit)(void *, ki_hole), void *);

void ki__emit(ki_routing *, int kind, int iteration, int net, const ki_wire *);
ki_wire ki__wire(ki_routing *, int net, int layer, const ki_hole *, int n);
void ki__push_wire(ki_routing *, ki_wire);
void ki__fail(ki_routing *, const char *fmt, ...);
void ki__route_bridges(ki_routing *, const ki_project *, const ki_nets *, const ki_route_options *);
void ki__route_copper(ki_routing *, const ki_project *, const ki_nets *, const ki_route_options *);

#endif
