"""Soft-gold solver for the shape-hole shorts: MLS-MPM (numba, deterministic).

The gold is an elastic-plastic dough (neo-Hookean + von Mises yield, no SVD:
Simo's b_e update) that only falls under real gravity. `% Soft` lowers its
stiffness and its yield stress: hard gold sits on the hole, soft gold flows into
every corner of the figure and keeps that cross-section after it comes out.
The skin is re-extracted every frame, so it never wrinkles or folds."""
import numpy as np
from numba import njit


@njit(cache=True, fastmath=True, error_model="numpy")
def _solid(x, y, z, D, g0, gh, zc, hz):
    """signed distance and normal to the slab with its hole (D: 2-D distance, <0 in the hole)"""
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
    r = 0.012                       # rounded edges
    A = e + r; Z = dz + r
    if A > 0 and Z > 0:
        l = np.sqrt(A * A + Z * Z)
        return l - r, gx * A / l, gy * A / l, s * Z / l
    if A > Z:
        return A - r, gx, gy, 0.0
    return Z - r, 0.0, 0.0, s


@njit(cache=True, fastmath=True, error_model="numpy")
def _run(x, v, C, b, J, pm, pv, K, mu, sy, visc, dx, dt, nsub, g, D, g0, gh, zc, hz, fric, straight, coh, plug):
    n = x.shape[0]
    inv = 1.0 / dx
    w = np.empty((3, 3)); A = np.empty((3, 3)); F = np.empty((3, 3)); T = np.empty((3, 3)); B = np.empty((3, 3))
    lo = np.empty(3, np.int64); hi = np.empty(3, np.int64)
    grid = np.zeros((1, 1, 1, 4))
    imp = 0.0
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
        # mean sinking speed of the gold still above the slab
        zt = zc + hz + 0.03
        vb = mb = vu = mu_ = 0.0
        zu = -1e9
        if plug > 0:
            for l in range(max(0, int(zt * inv) - lo[2]), sh[2]):
                for i in range(sh[0]):
                    for j in range(sh[1]):
                        if grid[i, j, l, 3] > 0:
                            vb += grid[i, j, l, 2]; mb += grid[i, j, l, 3]
            vb = vb / mb if mb > 0 else 0.0
            zu = zc - hz
            for l in range(max(0, int(zu * inv) - lo[2]), max(0, min(sh[2], int((zc + 0.5 * hz) * inv) - lo[2]))):
                for i in range(sh[0]):
                    for j in range(sh[1]):
                        if grid[i, j, l, 3] > 0:
                            vu += grid[i, j, l, 2]; mu_ += grid[i, j, l, 3]
            if mb < 0.04 * pm * n:          # (almost) everything is through: free fall
                mu_ = 0.0
            vu = vu / mu_ if mu_ > 0 else 0.0
        kp = 1.0 - np.exp(-plug * dt)
        ku = 1.0 - np.exp(-plug * dt)
        hang = 1.0
        for i in range(sh[0]):
            for j in range(sh[1]):
                for l in range(sh[2]):
                    m = grid[i, j, l, 3]
                    if m <= 0:
                        continue
                    a0 = grid[i, j, l, 0] / m; a1 = grid[i, j, l, 1] / m; a2 = grid[i, j, l, 2] / m - dt * g
                    z = (l + lo[2]) * dx
                    if mb > 0 and z > zt:
                        # surface tension: the top stays a smooth dome and sinks as one
                        # piece, it never caves in or folds over itself
                        a2 += kp * (vb - dt * g - a2)
                    elif mu_ > 0 and z < zu:
                        # what already came out hangs together: a clean bar with the
                        # profile of the figure instead of a stretched string
                        a2 += ku * (vu - hang * dt * g - a2)
                    if coh > 0 and z > zc + hz - 0.02:
                        # cohesion: gold lying on the slab is drawn in with the rest of the
                        # blob instead of being torn off and left behind
                        X = (i + lo[0]) * dx; Y = (j + lo[1]) * dx
                        r = np.sqrt(X * X + Y * Y) + 1e-9
                        q = coh * dt * min(1.0, r / 0.35) / r
                        a0 -= q * X; a1 -= q * Y
                    if abs(z - zc) < hz + 0.02:
                        d, nx, ny, nz = _solid((i + lo[0]) * dx, (j + lo[1]) * dx, z, D, g0, gh, zc, hz)
                        if d < 0:
                            vn = a0 * nx + a1 * ny + a2 * nz
                            if vn < 0:
                                a0 -= vn * nx; a1 -= vn * ny; a2 -= vn * nz
                                tl = np.sqrt(a0 * a0 + a1 * a1 + a2 * a2) + 1e-12
                                f = max(0.0, 1.0 + fric * vn / tl)
                                a0 *= f; a1 *= f; a2 *= f
                                imp += -vn * m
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
            if abs(x[p, 2] - zc) < hz:
                d, nx, ny, nz = _solid(x[p, 0], x[p, 1], x[p, 2], D, g0, gh, zc, hz)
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
    return imp / (pm * n)


class Dough:
    def __init__(self, R, dx, mu, sy, K=6e4, visc=0.0, coh=0.0, plug=0.0, rho=1000.0):
        self.plug = plug
        self.coh, self.hit = coh, False
        s = dx / 2
        a = np.arange(-int(R / s) - 1, int(R / s) + 2) * s + 0.37 * s
        P = np.stack(np.meshgrid(a, a, a, indexing="ij"), -1).reshape(-1, 3)
        self.X = P[np.linalg.norm(P, axis=1) < R - 0.25 * s]
        self.V0 = 4 / 3 * np.pi * R ** 3
        n = len(self.X)
        # skin weight: partial cells at the rim, so the ball starts perfectly round
        self.w = np.clip((R - np.linalg.norm(self.X, axis=1)) / s + 0.5, 0, 1)
        self.R, self.dx, self.pv = R, dx, self.V0 / n
        self.pm = rho * self.pv
        self.K, self.mu, self.sy, self.visc = max(K, 2 * mu), mu, sy, visc
        self.v = np.zeros((n, 3)); self.C = np.zeros((n, 3, 3)); self.J = np.ones(n)
        self.b = np.tile(np.eye(3), (n, 1, 1))
        c = np.sqrt((self.K + 4 / 3 * mu) / rho)
        self.dt = min(0.45 * dx / (c + 4.0), 0.15 * dx * dx * rho / max(visc, 1e-9))

    def place(self, z, vz):
        self.x = self.X + np.array([0, 0, z]); self.v[:, 2] = vz

    def set_slab(self, d2, zc, T, half=0.9, res=0.004):
        n = int(2 * half / res) + 1
        a = np.linspace(-half, half, n)
        X, Y = np.meshgrid(a, a, indexing="ij")
        self.slab = (d2(np.stack([X.ravel(), Y.ravel()], 1)).reshape(n, n), -half, res, zc, T / 2)

    def frame(self, fps=30, friction=0.0, g=9.81):
        n = int(np.ceil(1 / fps / self.dt))
        self.hit = self.hit or self.x[:, 2].min() < self.slab[3] + self.slab[4] + 0.05
        return _run(self.x, self.v, self.C, self.b, self.J, self.pm, self.pv, self.K, self.mu, self.sy, self.visc,
                    self.dx, 1 / fps / n, n, g, *self.slab, friction, 1.0, self.coh if self.hit else 0.0, self.plug if self.hit else 0.0)

    def attrs(self, V, k=10):
        """per skin vertex: rest position (the texture sticks to the gold) and velocity (motion blur)"""
        from scipy.spatial import cKDTree
        d, i = cKDTree(self.x).query(V, k=k)
        w = 1.0 / (d + 0.4 * self.dx) ** 2
        w /= w.sum(1, keepdims=True)
        return (self.X[i] * w[..., None]).sum(1), (self.v[i] * w[..., None]).sum(1)

    def skin(self, cell=0.0125, blur=1.5):
        return skin(self.x, self.pv, cell, blur, self.V0, self.w)


@njit(cache=True, fastmath=True)
def _splat(x, W, inv, lo, G):
    for p in range(x.shape[0]):
        a = (x[p, 0] - lo[0]) * inv; b = (x[p, 1] - lo[1]) * inv; c = (x[p, 2] - lo[2]) * inv
        i = int(a); j = int(b); k = int(c); a -= i; b -= j; c -= k
        for u in range(2):
            for v in range(2):
                for w in range(2):
                    G[i + u, j + v, k + w] += W[p] * (a if u else 1 - a) * (b if v else 1 - b) * (c if w else 1 - c)


def skin(x, pv, cell, blur, V0, w=None):
    """smooth closed surface around the particles that keeps the volume V0"""
    from scipy.ndimage import gaussian_filter, label
    from skimage.measure import marching_cubes
    w = np.ones(len(x)) if w is None else w
    lo = x.min(0) - 8 * cell
    G = np.zeros(tuple(np.ceil((x.max(0) - lo) / cell).astype(int) + 9))
    _splat(x, w, 1 / cell, lo, G)
    G = gaussian_filter(G * pv / cell ** 3, blur, truncate=3.5)
    # iso level that encloses exactly the gold volume
    s = np.sort(G.ravel())[::-1]
    iso = float(np.clip(s[min(int(V0 / cell ** 3), len(s) - 1)], 0.25, 0.6))
    # crumbs smaller than 0.4 % of the ball are not worth a mesh
    lab, n = label(G > iso)
    if n > 1:
        sz = np.bincount(lab.ravel())
        for k in range(1, n + 1):
            if sz[k] * cell ** 3 < 0.004 * V0:
                G[lab == k] = 0.5 * iso
    V, T, _, _ = marching_cubes(G, iso)
    return (V * cell + lo).astype(np.float32), T[:, ::-1].astype(np.int32)
