"""Soft gold falling through several stacked slabs, one hole each (same MLS-MPM dough as
bb/mpm.py; every bit of gold meets the slab nearest to it). No plug: the gold may be
crossing one floor while its tip already lands on the next."""
import numpy as np
from numba import njit

from .mpm import Dough, skin


@njit(cache=True, fastmath=True, error_model="numpy")
def _solid_round(x, y, z, D, g0, gh, zc, hz):
    """as mpm._solid with a bullnose rim: soft gold is squeezed in, not shaved off"""
    dz = abs(z - zc) - hz
    N = D.shape[0]
    u = (x - g0) / gh; t = (y - g0) / gh
    if u < 1 or t < 1 or u > N - 3 or t > N - 3:
        return dz, 0.0, 0.0, (1.0 if z > zc else -1.0)
    i = int(u); j = int(t); u -= i; t -= j
    a, b, c, d = D[i, j], D[i + 1, j], D[i, j + 1], D[i + 1, j + 1]
    e = -((1 - u) * (1 - t) * a + u * (1 - t) * b + (1 - u) * t * c + u * t * d)
    gx = -((1 - t) * (b - a) + t * (d - c)); gy = -((1 - u) * (c - a) + u * (d - b))
    l = np.sqrt(gx * gx + gy * gy) + 1e-12
    gx /= l; gy /= l
    s = 1.0 if z > zc else -1.0
    r = 0.95 * hz
    A = e + r; Z = dz + r
    if A > 0 and Z > 0:
        l = np.sqrt(A * A + Z * Z)
        return l - r, gx * A / l, gy * A / l, s * Z / l
    if A > Z:
        return A - r, gx, gy, 0.0
    return Z - r, 0.0, 0.0, s


@njit(cache=True, fastmath=True, error_model="numpy")
def _run_layers(x, v, C, b, J, pm, pv, K, mu, sy, visc, dx, dt, nsub, g, DS, g0, gh, zs, hz, fric, straight, coh, imp):
    n = x.shape[0]
    inv = 1.0 / dx
    w = np.empty((3, 3)); A = np.empty((3, 3)); F = np.empty((3, 3)); T = np.empty((3, 3)); B = np.empty((3, 3))
    lo = np.empty(3, np.int64); hi = np.empty(3, np.int64)
    grid = np.zeros((1, 1, 1, 4))
    nf = zs.shape[0]
    for s in range(nsub):
        for d in range(3):
            lo[d] = int(np.floor(x[:, d].min() * inv)) - 2
            hi[d] = int(np.floor(x[:, d].max() * inv)) + 4
        sh = hi - lo
        if grid.shape[0] < sh[0] or grid.shape[1] < sh[1] or grid.shape[2] < sh[2]:
            grid = np.zeros((sh[0] + 6, sh[1] + 6, sh[2] + 6, 4))
        else:
            grid[:sh[0], :sh[1], :sh[2]] = 0.0
        # ---- particles -> grid
        for p in range(n):
            bx = int(x[p, 0] * inv - lo[0] - 0.5 + 0.0); by = int(x[p, 1] * inv - lo[1] - 0.5); bz = int(x[p, 2] * inv - lo[2] - 0.5)
            fx = x[p, 0] * inv - lo[0] - bx; fy = x[p, 1] * inv - lo[1] - by; fz = x[p, 2] * inv - lo[2] - bz
            w[0, 0] = 0.5 * (1.5 - fx) ** 2; w[1, 0] = 0.75 - (fx - 1) ** 2; w[2, 0] = 0.5 * (fx - 0.5) ** 2
            w[0, 1] = 0.5 * (1.5 - fy) ** 2; w[1, 1] = 0.75 - (fy - 1) ** 2; w[2, 1] = 0.5 * (fy - 0.5) ** 2
            w[0, 2] = 0.5 * (1.5 - fz) ** 2; w[1, 2] = 0.75 - (fz - 1) ** 2; w[2, 2] = 0.5 * (fz - 0.5) ** 2
            tr = (b[p, 0, 0] + b[p, 1, 1] + b[p, 2, 2]) / 3.0
            pr = K * (J[p] - 1.0) * J[p]
            k = -dt * pv * 4.0 * inv * inv
            div = (C[p, 0, 0] + C[p, 1, 1] + C[p, 2, 2]) / 3.0
            for i in range(3):
                for j in range(3):
                    t = mu * b[p, i, j] + visc * (C[p, i, j] + C[p, j, i])
                    if i == j:
                        t += pr - mu * tr - 2 * visc * div
                    A[i, j] = k * t + pm * C[p, i, j]
            for i in range(3):
                dxx = (i - fx) * dx
                for j in range(3):
                    dy = (j - fy) * dx
                    wij = w[i, 0] * w[j, 1]
                    for l in range(3):
                        dz = (l - fz) * dx
                        ww = wij * w[l, 2]
                        gi, gj, gl = bx + i, by + j, bz + l
                        grid[gi, gj, gl, 0] += ww * (pm * v[p, 0] + A[0, 0] * dxx + A[0, 1] * dy + A[0, 2] * dz)
                        grid[gi, gj, gl, 1] += ww * (pm * v[p, 1] + A[1, 0] * dxx + A[1, 1] * dy + A[1, 2] * dz)
                        grid[gi, gj, gl, 2] += ww * (pm * v[p, 2] + A[2, 0] * dxx + A[2, 1] * dy + A[2, 2] * dz)
                        grid[gi, gj, gl, 3] += ww * pm
        # ---- grid update
        mx = my = mt = 0.0
        for i in range(sh[0]):
            for j in range(sh[1]):
                for l in range(sh[2]):
                    m = grid[i, j, l, 3]
                    if m <= 0:
                        continue
                    a0 = grid[i, j, l, 0] / m; a1 = grid[i, j, l, 1] / m; a2 = grid[i, j, l, 2] / m - dt * g
                    z = (l + lo[2]) * dx
                    q = 0
                    for e in range(1, nf):
                        if abs(z - zs[e]) < abs(z - zs[q]):
                            q = e
                    zc = zs[q]
                    if coh > 0 and zc + hz - 0.02 < z < zc + hz + 0.3:
                        # cohesion: gold lying on the slab is drawn in with the rest of the
                        # blob instead of being torn off and left behind
                        X = (i + lo[0]) * dx; Y = (j + lo[1]) * dx
                        r = np.sqrt(X * X + Y * Y) + 1e-9
                        c = coh * dt * min(1.0, r / 0.35) / r
                        a0 -= c * X; a1 -= c * Y
                    if abs(z - zc) < hz + 0.02:
                        d, nx, ny, nz = _solid_round((i + lo[0]) * dx, (j + lo[1]) * dx, z, DS[q], g0, gh, zc, hz)
                        if d < 0:
                            vn = a0 * nx + a1 * ny + a2 * nz
                            if vn < 0:
                                a0 -= vn * nx; a1 -= vn * ny; a2 -= vn * nz
                                tl = np.sqrt(a0 * a0 + a1 * a1 + a2 * a2) + 1e-12
                                f = max(0.0, 1.0 + fric * vn / tl)
                                a0 *= f; a1 *= f; a2 *= f
                                imp[q] += -vn * m / (pm * n)
                    grid[i, j, l, 0] = a0; grid[i, j, l, 1] = a1; grid[i, j, l, 2] = a2
                    mx += m * a0; my += m * a1; mt += m
        ox = straight * mx / mt; oy = straight * my / mt
        # ---- grid -> particles
        for p in range(n):
            bx = int(x[p, 0] * inv - lo[0] - 0.5); by = int(x[p, 1] * inv - lo[1] - 0.5); bz = int(x[p, 2] * inv - lo[2] - 0.5)
            fx = x[p, 0] * inv - lo[0] - bx; fy = x[p, 1] * inv - lo[1] - by; fz = x[p, 2] * inv - lo[2] - bz
            w[0, 0] = 0.5 * (1.5 - fx) ** 2; w[1, 0] = 0.75 - (fx - 1) ** 2; w[2, 0] = 0.5 * (fx - 0.5) ** 2
            w[0, 1] = 0.5 * (1.5 - fy) ** 2; w[1, 1] = 0.75 - (fy - 1) ** 2; w[2, 1] = 0.5 * (fy - 0.5) ** 2
            w[0, 2] = 0.5 * (1.5 - fz) ** 2; w[1, 2] = 0.75 - (fz - 1) ** 2; w[2, 2] = 0.5 * (fz - 0.5) ** 2
            v0 = v1 = v2 = 0.0
            B[:] = 0.0
            for i in range(3):
                for j in range(3):
                    wij = w[i, 0] * w[j, 1]
                    for l in range(3):
                        ww = wij * w[l, 2]
                        q0 = ww * (grid[bx + i, by + j, bz + l, 0] - ox)
                        q1 = ww * (grid[bx + i, by + j, bz + l, 1] - oy)
                        q2 = ww * grid[bx + i, by + j, bz + l, 2]
                        v0 += q0; v1 += q1; v2 += q2
                        a0 = i - fx; a1 = j - fy; a2 = l - fz
                        B[0, 0] += q0 * a0; B[0, 1] += q0 * a1; B[0, 2] += q0 * a2
                        B[1, 0] += q1 * a0; B[1, 1] += q1 * a1; B[1, 2] += q1 * a2
                        B[2, 0] += q2 * a0; B[2, 1] += q2 * a1; B[2, 2] += q2 * a2
            for i in range(3):
                for j in range(3):
                    C[p, i, j] = B[i, j] * 4.0 * inv
                    F[i, j] = dt * C[p, i, j] + (1.0 if i == j else 0.0)
            v[p, 0] = v0; v[p, 1] = v1; v[p, 2] = v2
            x[p, 0] += dt * v0; x[p, 1] += dt * v1; x[p, 2] += dt * v2
            q = 0
            for f_ in range(1, nf):
                if abs(x[p, 2] - zs[f_]) < abs(x[p, 2] - zs[q]):
                    q = f_
            zc = zs[q]
            if abs(x[p, 2] - zc) < hz:
                d, nx, ny, nz = _solid_round(x[p, 0], x[p, 1], x[p, 2], DS[q], g0, gh, zc, hz)
                if d < 0:
                    x[p, 0] -= d * nx; x[p, 1] -= d * ny; x[p, 2] -= d * nz
            det = (F[0, 0] * (F[1, 1] * F[2, 2] - F[1, 2] * F[2, 1]) - F[0, 1] * (F[1, 0] * F[2, 2] - F[1, 2] * F[2, 0])
                   + F[0, 2] * (F[1, 0] * F[2, 1] - F[1, 1] * F[2, 0]))
            J[p] = min(max(J[p] * det, 0.6), 1.5)
            c = det ** (-2.0 / 3.0)
            for i in range(3):
                for j in range(3):
                    T[i, j] = F[i, 0] * b[p, 0, j] + F[i, 1] * b[p, 1, j] + F[i, 2] * b[p, 2, j]
            for i in range(3):
                for j in range(3):
                    B[i, j] = c * (T[i, 0] * F[j, 0] + T[i, 1] * F[j, 1] + T[i, 2] * F[j, 2])
            tr = (B[0, 0] + B[1, 1] + B[2, 2]) / 3.0
            nn = 0.0
            for i in range(3):
                B[i, i] -= tr
                for j in range(3):
                    nn += B[i, j] * B[i, j]
            nn = np.sqrt(nn) * mu
            f = sy / nn if nn > sy else 1.0
            for i in range(3):
                for j in range(3):
                    b[p, i, j] = f * B[i, j] + (tr if i == j else 0.0)


class LayerDough(Dough):
    def set_floors(self, d2s, zs, T, half=0.9, res=0.004):
        n = int(2 * half / res) + 1
        a = np.linspace(-half, half, n)
        X, Y = np.meshgrid(a, a, indexing="ij")
        Q = np.stack([X.ravel(), Y.ravel()], 1)
        D = np.stack([d(Q).reshape(n, n) for d in d2s])
        self.floors = (D, -half, res, np.array(zs, float), T / 2)

    def frame(self, fps=30, friction=0.0, g=9.81):
        """one video frame; returns the blow taken by every floor"""
        n = int(np.ceil(1 / fps / self.dt))
        zs, hz = self.floors[3], self.floors[4]
        self.hit = self.hit or self.x[:, 2].min() < zs[0] + hz + 0.05
        imp = np.zeros(len(zs))
        _run_layers(self.x, self.v, self.C, self.b, self.J, self.pm, self.pv, self.K, self.mu, self.sy, self.visc,
                    self.dx, 1 / fps / n, n, g, *self.floors, friction, 1.0, self.coh if self.hit else 0.0, imp)
        return imp

    def skin(self, cell=0.0125, blur=1.5, crumb=0.03):
        """the biggest pieces only: torn-off shreds under `crumb` of the ball are left out"""
        from scipy.sparse import coo_matrix
        from scipy.sparse.csgraph import connected_components
        V, T = skin(self.x, self.pv, cell, blur, self.V0, self.w)
        e = np.concatenate([T[:, :2], T[:, 1:]])
        n, lab = connected_components(coo_matrix((np.ones(len(e)), e.T), (len(V), len(V))), directed=False)
        a, b, c = V[T].astype(float).transpose(1, 0, 2)
        vol = np.abs(np.bincount(lab[T[:, 0]], (a * np.cross(b, c)).sum(1) / 6, n))
        vol[vol.argmax()] = 9e9
        keep = vol[lab] > crumb * self.V0
        return V[keep], (np.cumsum(keep) - 1)[T[keep[T[:, 0]]]].astype(np.int32)
