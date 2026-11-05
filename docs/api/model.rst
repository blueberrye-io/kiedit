Data model
==========

Plain dataclasses, no behaviour beyond geometry.  A :class:`~kiedit.core.model.project.Project`
is a board plus placed components plus wires — that is the whole state, and
it is what gets saved, checked and exported.

Project
-------

.. automodule:: kiedit.core.model.project
   :members:
   :undoc-members:
   :show-inheritance:

Board
-----

.. automodule:: kiedit.core.model.board
   :members:
   :undoc-members:
   :show-inheritance:

Component
---------

.. automodule:: kiedit.core.model.component
   :members:
   :undoc-members:
   :show-inheritance:

Wire
----

.. automodule:: kiedit.core.model.wire
   :members:
   :undoc-members:
   :show-inheritance:

Board library
-------------

.. automodule:: kiedit.core.library.boards.loader
   :members:
   :undoc-members:

.. automodule:: kiedit.core.library.boards.generic
   :members:
   :undoc-members:

.. automodule:: kiedit.core.library.boards.breadboard
   :members:
   :undoc-members:

Component library
-----------------

.. automodule:: kiedit.core.library.components.library
   :members: get_component, list_components
   :undoc-members:

KiCad import
------------

.. automodule:: kiedit.core.library.kicad_import
   :members:
   :undoc-members:
