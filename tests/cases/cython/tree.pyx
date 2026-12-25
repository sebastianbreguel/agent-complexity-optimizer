# cython: language_level=3
cimport numpy as np
import numpy as np
from libc.math cimport sqrt

cdef np.double_t INFTY = np.inf

cdef class Pair:
    cdef readonly np.intp_t left
    cdef public double weight

    cdef double total(self, double[:] xs) nogil:
        cdef Py_ssize_t i
        cdef double out = 0
        for i in range(xs.shape[0]):
            out += <double> xs[i]
        return out


cpdef np.ndarray[np.double_t, ndim=1] deaths(np.ndarray tree,
                                             np.intp_t n_clusters=5):
    cdef np.ndarray[np.double_t, ndim=1] out = np.zeros(n_clusters)
    cdef np.intp_t cluster
    cdef list visited = [0]
    for cluster in range(n_clusters):
        out[cluster] = tree['lambda'][tree['parent'] == cluster].max()  # expect: mask-scan-in-loop
        if cluster in visited:  # expect: membership-in-loop
            continue
        visited.append(cluster)
    return out


cdef inline int unrolled(double *a, int n) except -1:
    cdef int i
    for i from 0 <= i < n:
        a[i] = sqrt(a[i])
    return 0
