/* Physical nets from geometry: union-find over (hole, layer) nodes.
 *
 * A wire joins the holes on its path within its own layer.  A component leg,
 * or wires soldered into one hole from both sides, join the two layers there.
 * A wire that merely passes over a hole on the other layer does not.
 * Net names are never consulted, otherwise a short could not be found. */
#include "internal.h"
#include <stdlib.h>
#include <string.h>

struct ki_netlist {
    int rows, cols;
    int *net;                       /* per node: net index or -1 */
    int n_nets;
    const char ***names;            /* per net: sorted declared names */
    int *n_names;
    char **strings; int n_strings;
    int **pin_net; int *n_pins, n_comps;
};

typedef struct { int *parent, *order, n; } forest;      /* parent -1: absent */

static void touch(forest *f, int x) {
    if (f->parent[x] < 0) { f->parent[x] = x; f->order[f->n++] = x; }
}
static int find(forest *f, int x) {
    while (f->parent[x] != x) x = f->parent[x] = f->parent[f->parent[x]];
    return x;
}
static void join(forest *f, int a, int b) {
    touch(f, a); touch(f, b);
    f->parent[find(f, a)] = find(f, b);
}

static int by_name(const void *a, const void *b) {
    return strcmp(*(const char *const *)a, *(const char *const *)b);
}

ki_netlist *ki_netlist_build(const ki_project *p) {
    const ki_board *b = p->board;
    int holes = b->rows * b->cols, nodes = 2 * holes;      /* node = hole + layer*holes */
    ki_netlist *l = ki__alloc(1, sizeof *l);
    l->rows = b->rows; l->cols = b->cols;
    forest f = { ki__alloc((size_t)nodes, sizeof(int)), ki__alloc((size_t)nodes, sizeof(int)), 0 };
    for (int i = 0; i < nodes; i++) f.parent[i] = -1;

    unsigned char *soldered = ki__alloc((size_t)holes, 1);
    for (int w = 0; w < p->n_wires; w++) {
        const pwire *k = &p->wires[w];
        for (int i = 0; i < k->n; i++) {
            int node = hole_id(b, k->path[i]) + k->layer * holes;
            touch(&f, node);
            if (i) join(&f, hole_id(b, k->path[i - 1]) + k->layer * holes, node);
        }
        if (k->n) {
            soldered[hole_id(b, k->path[0])] |= (unsigned char)(1 << k->layer);
            soldered[hole_id(b, k->path[k->n - 1])] |= (unsigned char)(1 << k->layer);
        }
    }
    for (int c = 0; c < p->n_comps; c++)
        for (int i = 0; i < p->comps[c].n; i++) {
            int h = hole_id(b, ki__pin(&p->comps[c], i));
            join(&f, h, h + holes);
        }
    for (int h = 0; h < holes; h++)
        if (soldered[h] == 3) join(&f, h, h + holes);
    if (ki_board_has_strips(b)) {
        int *first = ki__alloc((size_t)nodes, sizeof(int));     /* node + 1 */
        for (int i = 0; i < f.n; i++) {
            int node = f.order[i], layer = node / holes;
            int s = ki__strip(b, node % holes) + layer * holes;
            if (first[s]) join(&f, first[s] - 1, node); else first[s] = node + 1;
        }
        free(first);
    }

    l->net = ki__alloc((size_t)nodes, sizeof(int));
    int *of_root = ki__alloc((size_t)nodes, sizeof(int));
    for (int i = 0; i < nodes; i++) l->net[i] = -1;
    for (int i = 0; i < f.n; i++) {
        int root = find(&f, f.order[i]);
        if (!of_root[root]) of_root[root] = ++l->n_nets;
        l->net[f.order[i]] = of_root[root] - 1;
    }

    /* Declared names.  A wire is one conductor, so its first hole will do. */
    l->n_strings = p->n_names;
    l->strings = ki__alloc((size_t)p->n_names, sizeof *l->strings);
    for (int i = 0; i < p->n_names; i++) l->strings[i] = ki__strdup(p->names[i]);
    l->names = ki__alloc((size_t)l->n_nets, sizeof *l->names);
    l->n_names = ki__alloc((size_t)l->n_nets, sizeof *l->n_names);
    for (int w = 0; w < p->n_wires; w++) {
        const pwire *k = &p->wires[w];
        if (!k->n) continue;
        int net = l->net[hole_id(b, k->path[0]) + k->layer * holes], i = 0;
        while (i < l->n_names[net] && l->names[net][i] != l->strings[k->name]) i++;
        if (i < l->n_names[net]) continue;
        l->names[net] = ki__grow(l->names[net], i, sizeof **l->names);
        l->names[net][l->n_names[net]++] = l->strings[k->name];
    }
    for (int i = 0; i < l->n_nets; i++)
        if (l->n_names[i] > 1) qsort(l->names[i], (size_t)l->n_names[i], sizeof **l->names, by_name);

    l->n_comps = p->n_comps;
    l->pin_net = ki__alloc((size_t)p->n_comps, sizeof *l->pin_net);
    l->n_pins = ki__alloc((size_t)p->n_comps, sizeof *l->n_pins);
    for (int c = 0; c < p->n_comps; c++) {
        l->n_pins[c] = p->comps[c].n;
        l->pin_net[c] = ki__alloc((size_t)p->comps[c].n, sizeof(int));
        for (int i = 0; i < p->comps[c].n; i++)
            l->pin_net[c][i] = l->net[hole_id(b, ki__pin(&p->comps[c], i))];
    }
    free(of_root); free(soldered); free(f.parent); free(f.order);
    return l;
}

void ki_netlist_free(ki_netlist *l) {
    if (!l) return;
    for (int i = 0; i < l->n_nets; i++) free(l->names[i]);
    for (int i = 0; i < l->n_strings; i++) free(l->strings[i]);
    for (int i = 0; i < l->n_comps; i++) free(l->pin_net[i]);
    free(l->names); free(l->n_names); free(l->strings);
    free(l->pin_net); free(l->n_pins); free(l->net); free(l);
}

int ki_netlist_count(const ki_netlist *l) { return l->n_nets; }

int ki_netlist_at(const ki_netlist *l, int row, int col, int layer) {
    if (row < 0 || row >= l->rows || col < 0 || col >= l->cols || layer > 1) return -1;
    int h = row * l->cols + col, holes = l->rows * l->cols;
    if (layer >= 0) return l->net[h + layer * holes];
    return l->net[h] >= 0 ? l->net[h] : l->net[h + holes];
}

int ki_netlist_of_pin(const ki_netlist *l, int comp, int pin) {
    if (comp < 0 || comp >= l->n_comps || pin < 0 || pin >= l->n_pins[comp]) return -1;
    return l->pin_net[comp][pin];
}

int ki_netlist_name_count(const ki_netlist *l, int net) {
    return net < 0 || net >= l->n_nets ? 0 : l->n_names[net];
}

const char *ki_netlist_name(const ki_netlist *l, int net, int i) {
    return i < 0 || i >= ki_netlist_name_count(l, net) ? NULL : l->names[net][i];
}
