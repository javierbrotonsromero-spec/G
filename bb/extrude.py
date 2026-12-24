"""Clean extrusion for the levels that pass the hole.

The dough solver gives the impact and the pace (how much gold is through at each
frame). From the moment the gold enters the hole the skin blends into a
volume-exact piece: a soft cushion on the slab that fills the WHOLE figure, a bar
with the figure's profile underneath, and a pillow-shaped top and nose. So it
comes out shaped like the hole instead of as a ball with loose strings."""
import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve

CAP = 0.07          # share of the gold in the rounded top / nose


def _smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def pillow(d, cell):
    """soap-film cushion of volume 1 over the region d < 0"""
    M = d < 0
    n = int(M.sum())
    I = -np.ones(M.shape, int); I[M] = np.arange(n)
    i, j = np.nonzero(M)
    r, c = [np.arange(n)], [np.arange(n)]
    v = [np.full(n, 4.0)]
    for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        k = I[i + a, j + b]; q = k >= 0
        r.append(np.arange(n)[q]); c.append(k[q]); v.append(np.full(q.sum(), -1.0))
    h = np.zeros(M.shape)
    h[M] = np.sqrt(np.maximum(spsolve(coo_matrix((np.concatenate(v), (np.concatenate(r), np.concatenate(c)))).tocsc(), np.ones(n)), 0))
    return h / (h.sum() * cell * cell)


class Extrusion:
    def __init__(self, d2, ztop, R, frac_above, fps, cell, inset=0.006, g=9.81, settle=0.0):
        self.settle = settle        # > 0: the round top gives way to the figure earlier (separate holes)
        self.cell, self.ztop, self.R = cell, ztop, R
        self.V = V = 4 / 3 * np.pi * R ** 3
        a = np.arange(-int(0.95 / cell), int(0.95 / cell) + 1) * cell
        self.a = a
        X, Y = np.meshgrid(a, a, indexing="ij")
        self.r = np.hypot(X, Y)
        self.D = d2(np.stack([X.ravel(), Y.ravel()], 1)).reshape(X.shape) + inset
        self.mask = np.clip(0.5 - self.D / cell, 0, 1)
        self.A = self.mask.sum() * cell * cell
        self.nose = pillow(self.D, cell) * CAP * V
        # gold left on the slab, from the solver: smooth and never growing
        up = np.minimum.accumulate(gaussian_filter1d(np.asarray(frac_above, float), 1.0, mode="nearest"))
        self.w = _smooth(0.02, 0.20, 1 - up)
        n = len(up)
        self.e = np.clip((up - CAP) / (1 - CAP), 0, 1)
        self.zf = np.empty(n); self.vz = np.empty(n)
        out = V * (1 - up)
        L = np.maximum(out - CAP * V, 0) / self.A
        k0 = int(np.argmax(self.e <= 0)) if (self.e <= 0).any() else n
        Lend = V * (1 - 2 * CAP) / self.A
        v0 = (Lend - L[max(k0 - 3, 0)]) * fps / min(3, max(k0, 1))
        # the last gold enters between two frames: start the fall at that instant
        late = 0.0
        if 0 < k0 < n and up[k0 - 1] > up[k0]:
            late = float(np.clip((CAP - up[k0]) / (up[k0 - 1] - up[k0]), 0, 1))
        v0 = max(v0, (Lend - L[max(k0 - 1, 0)]) * fps / max(1 - late, 0.2) if late < 0.8 else v0)
        self.drop = np.zeros(n)
        for k in range(n):
            if k < k0:
                self.zf[k] = ztop - L[k]
                self.vz[k] = -(L[k] - L[max(k - 1, 0)]) * fps
            else:
                t = (k - k0 + late) / fps
                self.drop[k] = v0 * t + 0.5 * g * t * t
                self.zf[k] = ztop - Lend - self.drop[k]
                self.vz[k] = -(v0 + g * t)
        self.out, self.k0 = out, k0

    def columns(self, k):
        """height range of the gold over every (x, y), plus how much of the cell it covers"""
        V, c = self.V, self.cell
        nose = self.nose * min(1.0, self.out[k] / (CAP * V)) * self.mask
        lo = self.zf[k] - nose
        e = self.e[k]
        if e <= 0:
            return lo, self.zf[k] + V * (1 - 2 * CAP) / self.A + self.nose, self.mask, None, None
        # cushion: round while there is a lot of gold, the figure itself at the end
        rc = 1.12 * self.R * e ** (1 / 3)
        a, b = self.r - rc, self.D - 0.075 * e ** 0.6
        q = np.clip(0.5 + 0.5 * (b - a) / 0.10, 0, 1)
        if self.settle:
            q = q * _smooth(0.25 * self.settle, self.settle, e)
        d = b * (1 - q) + a * q - 0.10 * q * (1 - q) * min(1.0, 3 * e)
        d = np.minimum(d, self.D)
        hi = self.ztop + pillow(d, c) * (V * (CAP + (1 - CAP) * e))
        return lo, hi, self.mask, np.clip(0.5 - d / c, 0, 1), self.ztop

    def density(self, k, lo, shape):
        """gold share of every voxel of the grid that starts at lo"""
        c = self.cell
        zl, zh, m, m2, zt = self.columns(k)
        z = (lo[2] + np.arange(shape[2]) * c)[None, None]
        cov = lambda A, B: np.clip(np.minimum(z + c / 2, B[..., None]) - np.maximum(z - c / 2, A[..., None]), 0, c) / c
        if m2 is None:
            P = cov(zl, zh) * m[..., None]
        else:
            t = np.full_like(zl, zt)
            P = cov(zl, t) * m[..., None] + cov(t, zh) * m2[..., None]
        return P.astype(np.float32)

    def bounds(self, k):
        zl, zh, m, m2, _ = self.columns(k)
        M = (m if m2 is None else np.maximum(m, m2)) > 0
        return zl[m > 0].min(), zh[M].max()

    def skin(self, k, x, pv, blur, weight):
        """(V, T): solver skin blended into the clean piece"""
        from skimage.measure import marching_cubes
        from bb.mpm import _splat
        c, w = self.cell, self.w[k]
        z0, z1 = self.bounds(k)
        if w < 1:
            z0, z1 = min(z0, x[:, 2].min()), max(z1, x[:, 2].max())
        lo = np.array([self.a[0], self.a[0], z0 - 8 * c])
        shape = (len(self.a), len(self.a), int((z1 - z0) / c) + 18)
        G = self.density(k, lo, shape) * w
        if w < 1:
            S = np.zeros(shape)
            _splat(x, weight, 1 / c, lo, S)
            G = G + (1 - w) * S * pv / c ** 3
        G = gaussian_filter(G, blur, truncate=3.5)
        s = np.partition(G.ravel(), -int(self.V / c ** 3))[-int(self.V / c ** 3)]
        V, T, _, _ = marching_cubes(G, float(np.clip(s, 0.25, 0.6)))
        return (V * c + lo).astype(np.float32), T[:, ::-1].astype(np.int32)

    def attrs(self, k, V, rest, vel):
        """texture position and velocity: the piece slides down as one"""
        w = self.w[k]
        r2 = V - np.array([0, 0, self.zf[k] + 0.6], np.float32)
        v2 = np.zeros_like(V); v2[:, 2] = self.vz[k]
        if self.e[k] > 0:                       # the cushion sinks at its own pace
            q = _smooth(0.0, 0.1, V[:, 2] - self.ztop)
            v2[:, 2] *= 1 - 0.5 * q
        if w >= 1:
            return r2, v2
        return rest * (1 - w) + r2 * w, vel * (1 - w) + v2 * w
