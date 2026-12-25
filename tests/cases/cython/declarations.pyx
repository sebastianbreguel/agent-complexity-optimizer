cimport numpy as np

cdef extern from "math.h":
    ctypedef struct point:
        double x
        double y
    double sqrt(double x,
                double y)


def block_declarations(int64_t[:] xs, int64_t[:] ys):
    cdef:
        Py_ssize_t i, j, N = len(xs)
        ndarray[int64_t, ndim=1] out = np.empty(N,
                                                dtype=np.int64)
        int64_t *data = NULL
        object obj, res_value
        # a comment inside the block

        bint found = False
    for i in range(N):
        for j in range(len(ys)):  # expect: nested-loop
            if xs[i] == ys[j]:
                found = True
    return found


cdef class Index:
    cdef readonly:
        ndarray values
        Py_ssize_t length

    cdef (int, int) pairs(self, int64_t[:] xs, int64_t[:] ys):
        cdef int found = 0
        for i in range(len(xs)):
            for j in range(len(ys)):  # expect: nested-loop
                found += xs[i] == ys[j]
        return found, 0
