/* KiEdit core — board geometry, routing, netlist and placement in plain C11.
 *
 * One implementation for every front end: Python/Jupyter loads it through
 * ctypes, the macOS/iPad app imports it as a Swift package target.
 *
 * Conventions
 *  - Holes are (row, col), zero-based.  Layers: 0 = B.Cu, 1 = F.Cu.
 *  - Functions returning int give an index (>= 0) or a negative ki_status.
 *  - Strings are UTF-8 and copied.  Pointers inside a result stay valid until
 *    that result is freed.  A project borrows its board: free the board last.
 *  - No globals: different objects may be used from different threads.
 *  - Results depend only on the input, never on hash or pointer order.
 *  - Running out of memory aborts the process.
 */
#ifndef KIEDIT_H
#define KIEDIT_H

#include <stdbool.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define KI_VERSION 1
#define KI_MAX_HOLES 1000000

typedef enum {
    KI_OK = 0,
    KI_ERR_ARG = -1,          /* invalid argument */
    KI_ERR_BOUNDS = -2,       /* hole outside the board */
    KI_ERR_UNROUTABLE = -3,   /* see ki_routing_message() */
} ki_status;

enum { KI_LAYER_BACK = 0, KI_LAYER_FRONT = 1 };

typedef struct { int32_t row, col; } ki_hole;

typedef struct ki_board ki_board;
typedef struct ki_project ki_project;
typedef struct ki_nets ki_nets;
typedef struct ki_routing ki_routing;
typedef struct ki_netlist ki_netlist;

int ki_version(void);

/* ── Board ──────────────────────────────────────────────────────────── */

ki_board *ki_board_create(int rows, int cols, double pitch_mm);   /* NULL if invalid */
/* cols: 63 full, 30 half, 17 mini.  With rails: rows t+ t- a..j b- b+. */
ki_board *ki_board_breadboard(int cols, bool rails);
void ki_board_free(ki_board *);

int ki_board_set_channel(ki_board *, int after_row, double gap_mm);
int ki_board_add_gap(ki_board *, int after_row, double gap_mm);
int ki_board_add_strip_group(ki_board *, const int32_t *rows, int n);
int ki_board_add_bus_row(ki_board *, int row);
/* The first zone containing a hole decides whether it is free. */
int ki_board_add_zone(ki_board *, bool fixed, int row, int col, int rows, int cols);

int ki_board_rows(const ki_board *);
int ki_board_cols(const ki_board *);
bool ki_board_has_strips(const ki_board *);
bool ki_board_in_bounds(const ki_board *, int row, int col);
bool ki_board_is_free(const ki_board *, int row, int col);
bool ki_board_same_strip(const ki_board *, ki_hole a, ki_hole b);
void ki_board_pad_mm(const ki_board *, int row, int col, double *x, double *y);

/* ── Project: what is on the board ──────────────────────────────────── */

ki_project *ki_project_create(const ki_board *);
void ki_project_free(ki_project *);
/* pins: offsets from the origin before rotation; quarter_turns 0..3. */
int ki_project_add_component(ki_project *, const ki_hole *pins, int n_pins,
                             int row, int col, int quarter_turns);
int ki_project_add_wire(ki_project *, const char *net, int layer,
                        const ki_hole *path, int n);
int ki_project_component_count(const ki_project *);
int ki_project_component_position(const ki_project *, int comp,
                                  ki_hole *origin, int *quarter_turns);
int ki_project_pin(const ki_project *, int comp, int pin, ki_hole *out);
/* Holes beneath the body.  Returns their number; writes at most max. */
int ki_project_body(const ki_project *, int comp, ki_hole *out, int max);

typedef enum { KI_FITS, KI_OUTSIDE, KI_FIXED_ZONE, KI_OVERLAPS } ki_fit;
/* May a part go here?  skip: component to ignore while moving it, or -1.
 * On a conflict *where is the hole and *other the part in the way (or -1). */
int ki_project_fit(const ki_project *, const ki_hole *pins, int n_pins, int row,
                   int col, int quarter_turns, int skip, ki_hole *where, int *other);

/* For the rule check: reference designator, kind and pin names.  A pin is
 * open on purpose (no_connect) until it is first wired. */
int ki_project_describe(ki_project *, int comp, const char *ref, bool is_ic);
int ki_project_describe_pin(ki_project *, int comp, int pin, const char *name, bool no_connect);

/* ── Nets to route or to place by ───────────────────────────────────── */

ki_nets *ki_nets_create(void);
void ki_nets_free(ki_nets *);
int ki_nets_add(ki_nets *, const char *name);
int ki_nets_add_pad(ki_nets *, int net, int row, int col);     /* fixed hole */
int ki_nets_add_pin(ki_nets *, int net, int comp, int pin);    /* placement only */

/* ── Routing ────────────────────────────────────────────────────────── */

typedef struct {
    int32_t layer;            /* base layer */
    int32_t num_layers;       /* 1 or 2 */
    int32_t max_iterations;
    double bend_penalty, via_penalty, pfac0, pfac_mult, history_inc;
    /* Breadboard jumper wires, in units of one hole pitch. */
    double diagonal, crossing, covers, over_part, over_ic, under_part, off_rail;
    int32_t max_passes;
} ki_route_options;

typedef enum {
    KI_ITERATION_STARTED, KI_NET_STARTED, KI_WIRE_ADDED, KI_WIRE_RIPPED,
    KI_WIRE_REROUTED, KI_NET_ROUTED, KI_NET_FAILED, KI_ROUTE_COMPLETE,
} ki_event_kind;

typedef struct {
    int32_t net, layer, n;
    const ki_hole *path;
} ki_wire;

typedef struct {
    int32_t kind, iteration;
    int32_t net;              /* -1 if the event concerns no single net */
    ki_wire wire;             /* wire.n == 0 if the event carries no wire */
} ki_event;

void ki_route_options_init(ki_route_options *);
/* Perfboards: negotiated congestion.  Breadboards: jumper wires between
 * strips.  Never changes the project.  options may be NULL. */
ki_routing *ki_route(const ki_project *, const ki_nets *, const ki_route_options *);
void ki_routing_free(ki_routing *);
int ki_routing_status(const ki_routing *);
const char *ki_routing_message(const ki_routing *);
int ki_routing_wire_count(const ki_routing *);
ki_wire ki_routing_wire(const ki_routing *, int i);
int ki_routing_event_count(const ki_routing *);
ki_event ki_routing_event(const ki_routing *, int i);

/* ── Netlist: which holes are electrically one ──────────────────────── */

ki_netlist *ki_netlist_build(const ki_project *);
void ki_netlist_free(ki_netlist *);
int ki_netlist_count(const ki_netlist *);
/* layer -1: back side first, then front.  Returns a net index or -1. */
int ki_netlist_at(const ki_netlist *, int row, int col, int layer);
int ki_netlist_of_pin(const ki_netlist *, int comp, int pin);
/* Declared wire names in a physical net, sorted.  Two or more: a short. */
int ki_netlist_name_count(const ki_netlist *, int net);
const char *ki_netlist_name(const ki_netlist *, int net, int i);

/* ── Rule check ─────────────────────────────────────────────────────── */

typedef struct ki_report ki_report;
typedef enum { KI_ERROR, KI_WARNING } ki_severity;
typedef struct {
    int32_t severity;
    const char *rule;         /* "short", "net_split", "dangling_pin", ... */
    const char *message;
    int32_t comp, pin;        /* -1 if none */
    ki_hole hole;             /* row -1 if none */
    int32_t n_nets;
    const char *const *nets;  /* names, sorted */
} ki_finding;

/* power: warn about unwired supply pins.  decoupling: warn about ICs without
 * a capacitor nearby (a rough guess).  Errors come first. */
ki_report *ki_check(const ki_project *, bool power, bool decoupling);
void ki_report_free(ki_report *);
int ki_report_count(const ki_report *);
ki_finding ki_report_finding(const ki_report *, int i);

/* ── Placement: simulated annealing on wire length ──────────────────── */

/* Called at the start (epoch -1), after each epoch and at the end
 * (epoch == epochs); positions can be read from the project. */
typedef void (*ki_place_callback)(void *context, int epoch, double cost);

typedef struct {
    uint64_t seed;
    int32_t epochs;            /* default 80 */
    int32_t moves_per_epoch;   /* 0: automatic */
    const bool *fixed;         /* per component, or NULL */
    ki_place_callback callback;
    void *context;
} ki_place_options;

void ki_place_options_init(ki_place_options *);
double ki_hpwl(const ki_project *, const ki_nets *);       /* < 0 on error */
double ki_place(ki_project *, const ki_nets *, const ki_place_options *);

#ifdef __cplusplus
}
#endif
#endif
