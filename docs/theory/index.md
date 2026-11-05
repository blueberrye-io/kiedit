# Theory

Two long-form documents about how automatic routing actually works. They
are the background reading behind `kiedit/core/router.py`.

{doc}`routing-theory` builds the problem up from nothing, for a reader who
does not know the terms yet: one net with two pads (shortest path), one net
with many pads (spanning trees versus Steiner trees), many nets at once
(conflict resolution), then layers and vias. It ends with a glossary and
references to the literature.

{doc}`algorithms` is the companion tour of the **code**: every algorithm in
KiEdit, with its control flow, worked mini-examples, and the design
decisions that are not obvious from reading the source.

Read the first for the ideas, the second to find your way around the
implementation.

```{toctree}
:maxdepth: 2

routing-theory
algorithms
```
