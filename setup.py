"""Builds the C core into the package.

It is a plain C library loaded with ctypes, not a Python extension module;
declaring it as one lets pip compile it.  ``optional``: without a working
C compiler the installation succeeds and KiEdit computes in Python.
"""

from glob import glob

from setuptools import Extension, setup

setup(ext_modules=[Extension(
    "kiedit._ckiedit",
    sources=sorted(glob("ccore/Sources/CKiEdit/*.c")),
    include_dirs=["ccore/Sources/CKiEdit/include"],
    # No fused multiply-add: C and Python must round alike.
    extra_compile_args=["-std=c11", "-O2", "-ffp-contract=off"],
    optional=True,
)])
