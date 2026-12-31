/* Rule check on the geometric netlist: find mistakes before soldering. */
#include "internal.h"
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { DECOUPLE_NEAR = 5 };     /* holes between capacitor and supply pin */

static const char *const SUPPLY[] = {
    "VCC", "VDD", "VS", "VCC1", "VCC2", "AVCC", "V+",
    "GND", "GND2", "VSS", "VEE", "V-", "AGND",
};

typedef struct { ki_finding f; char *message; const char **nets; const char *ref; int seq; } entry;

struct ki_report {
    ki_netlist *netlist;        /* owns the net names */
    entry *v; int n;
    char **refs; int n_refs;
};

typedef struct { int pins; ki_hole lowest; } netinfo;

static bool is_supply(const component *c, int pin) {
    const char *name = c->info[pin].name;
    for (size_t i = 0; name && i < sizeof SUPPLY / sizeof *SUPPLY; i++)
        if (!strcmp(name, SUPPLY[i])) return true;
    return false;
}

/* "C1" is a capacitor, "CON1" is not: compare all letters of the ref. */
static bool is_capacitor(const component *c) {
    int letters = 0;
    bool yes = false;
    for (const char *s = c->ref ? c->ref : ""; *s; s++) {
        bool other = (unsigned char)*s >= 0x80;     /* any non-ASCII counts as a letter */
        if (!other && !((*s >= 'A' && *s <= 'Z') || (*s >= 'a' && *s <= 'z'))) continue;
        letters++;
        yes = *s == 'C' || *s == 'c';
    }
    return letters == 1 && yes;
}

static entry *add(ki_report *r, int severity, const char *rule, const char *fmt, ...) {
    va_list a, b;
    va_start(a, fmt);
    va_copy(b, a);
    int n = vsnprintf(NULL, 0, fmt, a);
    char *message = ki__alloc((size_t)n + 1, 1);
    vsnprintf(message, (size_t)n + 1, fmt, b);
    va_end(b);
    va_end(a);
    r->v = ki__grow(r->v, r->n, sizeof *r->v);
    entry *e = &r->v[r->n];
    *e = (entry){ .message = message, .seq = r->n++ };
    e->f = (ki_finding){ severity, rule, message, -1, -1, { -1, -1 }, 0, NULL };
    return e;
}

static void name_nets(entry *e, const char *const *names, int n) {
    e->nets = ki__alloc((size_t)n, sizeof *e->nets);
    for (int i = 0; i < n; i++) e->nets[i] = names[i];
    e->f.n_nets = n;
}

static void at_pin(entry *e, const ki_report *r, const ki_project *p, int comp, int pin) {
    e->f.comp = comp;
    e->f.pin = pin;
    e->f.hole = ki__pin(&p->comps[comp], pin);
    e->ref = r->refs[comp];
}

static const char **net_names(const ki_netlist *l, int net, int *n) {
    *n = ki_netlist_name_count(l, net);
    const char **names = ki__alloc((size_t)*n, sizeof *names);
    for (int i = 0; i < *n; i++) names[i] = ki_netlist_name(l, net, i);
    return names;
}

static char *joined(const char **names, int n, const char *sep) {
    size_t len = 1, at = 0;
    for (int i = 0; i < n; i++) len += strlen(names[i]) + strlen(sep);
    char *s = ki__alloc(len, 1);
    for (int i = 0; i < n; i++) at += (size_t)snprintf(s + at, len - at, "%s%s", i ? sep : "", names[i]);
    return s;
}

static int by_name(const void *a, const void *b) {
    return strcmp(*(const char *const *)a, *(const char *const *)b);
}

static void check_nets(ki_report *r, const netinfo *info) {
    const ki_netlist *l = r->netlist;
    const char **all = NULL;                            /* one entry per (net, name) */
    int n_all = 0;
    for (int net = 0; net < ki_netlist_count(l); net++) {
        int n;
        const char **names = net_names(l, net, &n);
        if (n > 1) {
            char *list = joined(names, n, ", ");
            entry *e = add(r, KI_ERROR, "short", "nets %s are electrically connected", list);
            e->f.hole = info[net].lowest;
            name_nets(e, names, n);
            free(list);
        }
        if (n && info[net].pins < 2) {
            char *list = joined(names, n, "/");
            entry *e = add(r, KI_WARNING, "single_pin_net", "net '%s' connects only %d pin(s)",
                           list, info[net].pins);
            e->f.hole = info[net].lowest;
            name_nets(e, names, n);
            free(list);
        }
        for (int i = 0; i < n; i++) {
            all = ki__grow(all, n_all, sizeof *all);
            all[n_all++] = names[i];
        }
        free(names);
    }
    if (n_all) qsort(all, (size_t)n_all, sizeof *all, by_name);
    for (int i = 0, k; i < n_all; i = k) {
        for (k = i + 1; k < n_all && !strcmp(all[i], all[k]);) k++;
        if (k - i < 2) continue;
        entry *e = add(r, KI_ERROR, "net_split", "net '%s' is split into %d disconnected pieces", all[i], k - i);
        name_nets(e, &all[i], 1);
    }
    free(all);
}

static bool capacitor_near(const ki_project *p, const component *ic, bool *has_supply) {
    *has_supply = false;
    for (int i = 0; i < ic->n; i++) {
        if (!is_supply(ic, i)) continue;
        *has_supply = true;
        ki_hole a = ki__pin(ic, i);
        for (int c = 0; c < p->n_comps; c++)
            for (int k = 0; is_capacitor(&p->comps[c]) && k < p->comps[c].n; k++) {
                ki_hole b = ki__pin(&p->comps[c], k);
                if (abs(a.row - b.row) + abs(a.col - b.col) <= DECOUPLE_NEAR) return true;
            }
    }
    return false;
}

static int by_entry(const void *a, const void *b) {
    const entry *x = a, *y = b;
    if (x->f.severity != y->f.severity) return x->f.severity - y->f.severity;
    int k = strcmp(x->f.rule, y->f.rule);
    if (!k) k = strcmp(x->ref ? x->ref : "", y->ref ? y->ref : "");
    if (k) return k;
    ki_hole p = x->f.hole, q = y->f.hole;
    if (p.row < 0) p = (ki_hole){ 0, 0 };
    if (q.row < 0) q = (ki_hole){ 0, 0 };
    if (p.row != q.row) return p.row - q.row;
    if (p.col != q.col) return p.col - q.col;
    return x->seq - y->seq;
}

ki_report *ki_check(const ki_project *p, bool power, bool decoupling) {
    const ki_board *b = p->board;
    ki_report *r = ki__alloc(1, sizeof *r);
    r->netlist = ki_netlist_build(p);
    r->n_refs = p->n_comps;
    r->refs = ki__alloc((size_t)p->n_comps, sizeof *r->refs);
    for (int c = 0; c < p->n_comps; c++)
        r->refs[c] = ki__strdup(p->comps[c].ref ? p->comps[c].ref : "");

    netinfo *info = ki__alloc((size_t)ki_netlist_count(r->netlist), sizeof *info);
    for (int h = b->rows * b->cols - 1; h >= 0; h--)
        for (int layer = 0; layer < 2; layer++) {
            int net = ki_netlist_at(r->netlist, h / b->cols, h % b->cols, layer);
            if (net >= 0) info[net].lowest = id_hole(b, h);
        }
    ki_hole *pin_at = ki__alloc((size_t)(b->rows * b->cols), sizeof *pin_at);  /* {comp + 1, pin} */
    for (int c = 0; c < p->n_comps; c++)
        for (int i = 0; i < p->comps[c].n; i++) {
            info[ki_netlist_of_pin(r->netlist, c, i)].pins++;
            pin_at[hole_id(b, ki__pin(&p->comps[c], i))] = (ki_hole){ c + 1, i };
        }

    check_nets(r, info);
    for (int c = 0; c < p->n_comps; c++) {
        const component *k = &p->comps[c];
        for (int i = 0; i < k->n; i++) {
            int net = ki_netlist_of_pin(r->netlist, c, i);
            if (ki_netlist_name_count(r->netlist, net) || info[net].pins >= 2) continue;
            if (!k->info[i].no_connect)
                at_pin(add(r, KI_ERROR, "dangling_pin", "expected to be connected but is floating"), r, p, c, i);
            else if (power && is_supply(k, i))
                at_pin(add(r, KI_WARNING, "power_unconnected", "power pin %s is not connected",
                           k->info[i].name), r, p, c, i);
        }
        bool has_supply;
        if (decoupling && k->is_ic && !capacitor_near(p, k, &has_supply) && has_supply) {
            entry *e = add(r, KI_WARNING, "decoupling_missing", "no decoupling capacitor near its power pins");
            e->f.comp = c;
            e->ref = r->refs[c];
        }
    }
    /* A wire whose inside runs over a pin.  Pins already in use are trusted. */
    for (int w = 0; w < p->n_wires; w++)
        for (int i = 1; i < p->wires[w].n - 1; i++) {
            ki_hole owner = pin_at[hole_id(b, p->wires[w].path[i])];
            if (!owner.row || !p->comps[owner.row - 1].info[owner.col].no_connect) continue;
            const pwire *k = &p->wires[w];
            int net = ki_netlist_at(r->netlist, k->path[0].row, k->path[0].col, k->layer), at = 0;
            while (strcmp(ki_netlist_name(r->netlist, net, at), p->names[k->name])) at++;
            const char *name = ki_netlist_name(r->netlist, net, at);
            entry *e = add(r, KI_WARNING, "wire_through_pin", "wire '%s' routes through this pin", name);
            at_pin(e, r, p, owner.row - 1, owner.col);
            name_nets(e, &name, 1);
        }
    if (r->n) qsort(r->v, (size_t)r->n, sizeof *r->v, by_entry);
    for (int i = 0; i < r->n; i++) r->v[i].f.nets = r->v[i].nets;
    free(info); free(pin_at);
    return r;
}

void ki_report_free(ki_report *r) {
    if (!r) return;
    for (int i = 0; i < r->n; i++) { free(r->v[i].message); free(r->v[i].nets); }
    for (int i = 0; i < r->n_refs; i++) free(r->refs[i]);
    ki_netlist_free(r->netlist);
    free(r->v); free(r->refs); free(r);
}

int ki_report_count(const ki_report *r) { return r->n; }

ki_finding ki_report_finding(const ki_report *r, int i) {
    return i < 0 || i >= r->n ? (ki_finding){ -1, "", "", -1, -1, { -1, -1 }, 0, NULL } : r->v[i].f;
}
