"""Number of stored values in each row of a sparse matrix."""

import numpy as np
import scipy.sparse

N = 1000


def make_input(n):
    rows = np.arange(n)
    return (scipy.sparse.coo_matrix((np.ones(n), (rows, (rows * 7) % n)), shape=(n, n)),)


def before(matrix):
    counts = []
    for row in range(matrix.shape[0]):
        counts.append(int(matrix.tocsr()[row].nnz))
    return counts


def after(matrix):
    return np.diff(matrix.tocsr().indptr).tolist()
