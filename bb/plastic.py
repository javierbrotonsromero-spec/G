"""Plastic soft-metal solver (numpy, deterministic).

Model = "cage + Mesh Deform" done in code:
  * Simulation cage: a regular lattice of ~1.5-4k nodes filling the object.
  * Every node owns a cluster (itself + its 26 neighbours). Each substep the
    clusters are shape-matched (Fast Lattice Shape Matching) to a
    volume-preserving goal, so the object can bend and squash but never
    inflates or shrinks.
  * Plasticity: when a cluster is strained beyond its yield, its rest shape
    flows towards the deformed shape. The dent is KEPT (soft metal /
    plasticine), so nothing springs back or wobbles.
  * Internal velocity damping relative to the rigid motion + a sleep phase:
    impacts settle in a few frames.
  * Render surface: a dense mesh embedded in the cage with quadratic
    B-spline weights (C1 continuous -> no facets in the reflections).
  * Collisions act on the embedded surface itself (not on the cage), with
    zero restitution and high friction.

softness_params(s) is the single "% Soft -> parameters" table."""
import numpy as np


# ------------------------------------------------------------------ table
def _lerp_log(a, b, t):
    return float(np.exp(np.log(a) + (np.log(b) - np.log(a)) * t))


def softness_params(s):
    """% Soft (0..1) -> solver parameters. Smooth and monotonic so any
    intermediate value is valid."""
    s = float(np.clip(s, 0.0, 1.0))
    e = s ** 1.25
    return dict(
        softness=s,
        rigid=float(np.clip(1.0 - s / 0.32, 0.0, 1.0) ** 2),  # global rigid blend (low % only)
        alpha=_lerp_log(0.9, 0.012, s ** 2.0),                    # cluster stiffness / iteration
        beta=min(1.0, 0.35 + 0.65 * e),                    # allowed iso-linear shear
        yield_=_lerp_log(0.30, 0.004, s ** 1.4),           # strain before plastic flow
        flow=0.0 if s < 0.02 else 0.15 + 0.75 * e,         # plastic flow rate / substep
        damping=0.06 - 0.025 * s,                           # internal velocity damping / substep
        friction=0.7 - 0.4 * s,
        settle_delay=0.22 * e ** 1.5,                    # s of free slump after the impact
        settle_time=0.10 + 0.15 * e,                       # s after impact until it is fully set
        sleep_speed=0.06,                                  # m/s: below this the body is put to rest
        sleep_after=int(4 + 40 * e),                       # substeps slow before sleeping
    )


SOFT_TABLE_PCT = [0, 10, 20, 25, 30, 40, 50, 60, 70, 75, 80, 90, 100]


def table_rows():
    rows = []
    for p in SOFT_TABLE_PCT:
        q = softness_params(p / 100)
        rows.append((p, q["rigid"], q["alpha"], q["beta"], q["yield_"], q["flow"], q["damping"], q["friction"]))
    return rows


# ------------------------------------------------------------------ B-spline embedding
def _bspline_w(u):
    """Quadratic B-spline weights for offsets -1, 0, +1 (u in [-.5, .5])."""
    return np.stack([0.5 * (0.5 - u) ** 2, 0.75 - u * u, 0.5 * (0.5 + u) ** 2], -1)


_OFFS = np.array([(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)])


class PlasticBody:
    def __init__(self, surf_verts, surf_tris, inside_fn, h, softness,
                 render_verts=None, position=(0, 0, 0), velocity=(0, 0, 0),
                 contact_verts=None, ang_velocity=(0, 0, 0)):
        """surf_verts/tris: closed surface (rest pose, centred at origin).
        inside_fn(P) -> bool array: inside the solid. h: lattice spacing."""
        self.p = softness_params(softness)
        self.h = h
        sv = np.asarray(surf_verts, float)
        lo = sv.min(0) - 2.5 * h
        hi = sv.max(0) + 2.5 * h
        dims = np.ceil((hi - lo) / h).astype(int) + 1
        self.lo = lo
        g = np.stack(np.meshgrid(*[np.arange(d) for d in dims], indexing="ij"), -1).reshape(-1, 3)
        P = lo + g * h
        need = inside_fn(P)
        # every embedded point needs its full 3x3x3 neighbourhood
        pts = [sv] + ([np.asarray(render_verts, float)] if render_verts is not None else [])
        allp = np.concatenate(pts)
        near = np.rint((allp - lo) / h).astype(int)
        mark = np.zeros(dims, bool)
        mark.reshape(-1)[need] = True
        for o in _OFFS:
            ijk = near + o
            mark[ijk[:, 0], ijk[:, 1], ijk[:, 2]] = True
        idx = -np.ones(dims, int)
        nodes = np.argwhere(mark)
        idx[nodes[:, 0], nodes[:, 1], nodes[:, 2]] = np.arange(len(nodes))
        self.grid_idx = idx
        self.dims = dims
        self.rest0 = lo + nodes * h
        self.n = len(nodes)
        # clusters: node + 26 neighbours (missing -> -1)
        nb = nodes[:, None, :] + _OFFS[None]
        ok = np.all((nb >= 0) & (nb < dims), -1)
        nbc = np.clip(nb, 0, dims - 1)
        cl = idx[nbc[..., 0], nbc[..., 1], nbc[..., 2]]
        cl[~ok] = -1
        self.cmask = (cl >= 0).astype(float)
        self.cl = np.where(cl >= 0, cl, 0)
        self.ccount = self.cmask.sum(1)
        self.node_cnt = np.bincount(self.cl.ravel(), self.cmask.ravel(), self.n)
        # per-cluster rest offsets (plasticity edits these)
        self.rest_now = self.rest0.copy()
        self.Q = self._cluster_offsets(self.rest0)
        self._update_aqq()
        # embedding of the collision surface and of the render surface
        self.surf_tris = np.asarray(surf_tris)
        self.emb_s = self.embed(sv)
        self.emb_r = self.embed(np.asarray(render_verts, float)) if render_verts is not None else None
        self.emb_c = self.embed(np.asarray(contact_verts, float)) if contact_verts is not None else self.emb_s
        # state
        pos = np.asarray(position, float)
        self.x = self.rest0 + pos
        w = np.asarray(ang_velocity, float)
        self.v = np.tile(np.asarray(velocity, float), (self.n, 1)) + np.cross(w, self.rest0)
        self.V0 = 0.0
        self.V0 = self.surface_volume()
        self.size = float(np.ptp(sv, 0).max())
        self.sleep = 0
        self.t_hit = None
        self.frozen = False
        self.impact = 0.0
        self.contact_frac = 0.0

    # -------------------------------------------------------------- embedding
    def embed(self, P):
        f = (P - self.lo) / self.h
        c = np.rint(f).astype(int)
        u = f - c
        wx, wy, wz = _bspline_w(u[:, 0]), _bspline_w(u[:, 1]), _bspline_w(u[:, 2])
        W = (wx[:, :, None, None] * wy[:, None, :, None] * wz[:, None, None, :]).reshape(len(P), 27)
        ijk = c[:, None, :] + _OFFS[None]
        I = self.grid_idx[ijk[..., 0], ijk[..., 1], ijk[..., 2]]
        assert (I >= 0).all(), "embedding outside the lattice"
        return I, W

    def eval(self, emb, x=None):
        I, W = emb
        x = self.x if x is None else x
        return np.einsum("pk,pkd->pd", W, x[I])

    def surface(self, x=None):
        return self.eval(self.emb_s, x)

    def render_surface(self):
        return self.eval(self.emb_r)

    def surface_volume(self, x=None):
        s = self.surface(x)
        t = self.surf_tris
        a, b, c = s[t[:, 0]], s[t[:, 1]], s[t[:, 2]]
        return float(np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0)

    # -------------------------------------------------------------- clusters
    def _cluster_offsets(self, x):
        X = x[self.cl] * self.cmask[..., None]
        cm = X.sum(1) / self.ccount[:, None]
        return (x[self.cl] - cm[:, None]) * self.cmask[..., None]

    def _update_aqq(self):
        A = np.einsum("nki,nkj->nij", self.Q, self.Q)
        self.Aqq_inv = np.linalg.inv(A + 1e-9 * np.eye(3))

    def _cluster_fit(self, x):
        X = x[self.cl]
        cm = (X * self.cmask[..., None]).sum(1) / self.ccount[:, None]
        D = (X - cm[:, None]) * self.cmask[..., None]
        Apq = np.einsum("nki,nkj->nij", D, self.Q)
        U, S, Vt = np.linalg.svd(Apq)
        R = U @ Vt
        neg = np.linalg.det(R) < 0
        if neg.any():
            U[neg, :, 2] *= -1
            R[neg] = U[neg] @ Vt[neg]
        A = Apq @ self.Aqq_inv
        det = np.linalg.det(A)
        good = det > 1e-4
        Aiso = np.where(good[:, None, None], A / np.cbrt(np.where(good, det, 1.0))[:, None, None], R)
        return cm, R, Aiso, D

    def _shape_match(self, x, alpha, beta):
        cm, R, Aiso, _ = self._cluster_fit(x)
        M = beta * Aiso + (1 - beta) * R
        G = np.einsum("nij,nkj->nki", M, self.Q) + cm[:, None]
        G *= self.cmask[..., None]
        acc = np.zeros_like(x)
        flat = self.cl.ravel()
        for d in range(3):
            acc[:, d] = np.bincount(flat, G[..., d].ravel(), self.n)
        goal = acc / self.node_cnt[:, None]
        x += alpha * (goal - x)

    def _rigid_match(self, x, k):
        c = x.mean(0)
        q = self.rest_now - self.rest_now.mean(0)
        Apq = (x - c).T @ q
        U, S, Vt = np.linalg.svd(Apq)
        R = U @ Vt
        if np.linalg.det(R) < 0:
            U[:, -1] *= -1
            R = U @ Vt
        x += k * (q @ R.T + c - x)

    def _plastic(self, x):
        """Compatible plasticity: one global rest configuration. Nodes whose
        clusters are strained beyond the yield move their rest position
        towards the current (de-rotated) shape, so the dent is kept and no
        conflicting rest shapes can create ghost forces (no drift, no
        endless wobble)."""
        p = self.p
        if p["flow"] <= 0:
            return
        cm, R, Aiso, D = self._cluster_fit(x)
        S = np.einsum("nji,njk->nik", R, Aiso)    # R^T Aiso, rotation removed
        E = np.linalg.norm(S - np.eye(3), axis=(1, 2))
        wc = np.clip(1 - p["yield_"] / np.maximum(E, 1e-9), 0, 1)
        if not (wc > 0).any():
            return
        wn = np.bincount(self.cl.ravel(), (self.cmask * wc[:, None]).ravel(), self.n) / self.node_cnt
        Xr = self.rest_now
        c, cr = x.mean(0), Xr.mean(0)
        Apq = (x - c).T @ (Xr - cr)
        U, _, Vt = np.linalg.svd(Apq)
        Rg = U @ Vt
        if np.linalg.det(Rg) < 0:
            U[:, -1] *= -1
            Rg = U @ Vt
        y = (x - c) @ Rg + cr
        self.rest_now = Xr + (p["flow"] * wn)[:, None] * (y - Xr)
        self.Q = self._cluster_offsets(self.rest_now)
        self._update_aqq()

    def _adopt_current_shape(self):
        x = self.x
        Xr = self.rest_now
        c, cr = x.mean(0), Xr.mean(0)
        U, _, Vt = np.linalg.svd((x - c).T @ (Xr - cr))
        Rg = U @ Vt
        if np.linalg.det(Rg) < 0:
            U[:, -1] *= -1
            Rg = U @ Vt
        self.rest_now = (x - c) @ Rg + cr
        self.Q = self._cluster_offsets(self.rest_now)
        self._update_aqq()

    def _volume(self, x, k=1.0):
        """Global volume constraint on the embedded surface, mapped back to
        the cage nodes through the embedding weights (constant volume)."""
        I, W = self.emb_s
        s = np.einsum("pk,pkd->pd", W, x[I])
        t = self.surf_tris
        a, b, c = s[t[:, 0]], s[t[:, 1]], s[t[:, 2]]
        V = np.einsum("ij,ij->i", a, np.cross(b, c)).sum() / 6.0
        C = V - self.V0
        if abs(C) < 1e-5 * abs(self.V0):
            return
        fn = np.cross(b - a, c - a) / 6.0
        gs = np.zeros_like(s)
        for j in range(3):
            for d in range(3):
                gs[:, d] += np.bincount(t[:, j], fn[:, d], len(s))
        gn = np.zeros_like(x)
        for d in range(3):
            gn[:, d] = np.bincount(I.ravel(), (W * gs[:, d:d + 1]).ravel(), self.n)
        lam = C / max((gn * gn).sum(), 1e-12)
        x -= k * lam * gn

    # -------------------------------------------------------------- collisions
    def _collide_nodes(self, x, world, t):
        """Keep the cage itself out of the obstacles (allowing the outer
        node layer, which lies outside the surface, up to ~1 cell of
        penetration) so the interior can never fold over the contact."""
        d = world.sdf(x, t)
        lim = -1.6 * self.h
        m = d < lim
        if m.any():
            dd, nn = world.sdf_grad(x[m], t)
            x[m] += (lim - dd)[:, None] * nn

    def _collide(self, x, xprev, world, t, friction):
        I, W = self.emb_c
        s = np.einsum("pk,pkd->pd", W, x[I])
        d = world.sdf(s, t)
        th = 0.002
        m = d < th
        if not m.any():
            return 0
        dd, nn = world.sdf_grad(s[m], t)
        corr = (th - dd)[:, None] * nn
        sp = np.einsum("pk,pkd->pd", W[m], xprev[I[m]])
        mv = (s[m] + corr) - sp
        tang = mv - (mv * nn).sum(1, keepdims=True) * nn
        corr -= friction * tang
        Wm, Im = W[m], I[m]
        acc = np.zeros_like(x)
        ws = np.bincount(Im.ravel(), Wm.ravel(), self.n)
        for dd_ in range(3):
            acc[:, dd_] = np.bincount(Im.ravel(), (Wm * corr[:, dd_:dd_ + 1]).ravel(), self.n)
        hit = ws > 1e-9
        x[hit] += acc[hit] / ws[hit, None]
        self.last_contact_n = nn
        return int(m.sum())

    # -------------------------------------------------------------- step
    def step(self, dt, world, t, iters=3, gravity=-9.81):
        p = self.p
        v_pre = self.v.mean(0).copy()
        self.v[:, 2] += gravity * dt
        # internal damping relative to the rigid motion (linear + angular)
        c = self.x.mean(0)
        r = self.x - c
        vm = self.v.mean(0)
        L = np.cross(r, self.v - vm).sum(0)
        Iner = (r * r).sum() * np.eye(3) - r.T @ r
        w = np.linalg.solve(Iner + 1e-9 * np.eye(3), L)
        vr = vm + np.cross(w, r)
        damp = p["damping"]
        if self.t_hit is not None:
            # the material "sets" after the impact: dissipation ramps up so
            # the deformation happens once and then stops (no creep, no wobble)
            u = min(1.0, max(0.0, (t - self.t_hit - p["settle_delay"]) / p["settle_time"]))
            damp = damp + (0.55 - damp) * u * u * (3 - 2 * u)
        self.v = vr + (self.v - vr) * (1 - damp)
        visc = p.get("visc", 0.0)
        if visc > 0 and not self.frozen:
            # paste viscosity (XSPH): each node's velocity is pulled towards the
            # mean of its 3x3x3 neighbourhood. Damps node-scale wrinkles,
            # leaves the bulk flow (and gravity) untouched.
            nb = (self.v[self.cl] * self.cmask[..., None]).sum(1) / self.ccount[:, None]
            self.v += visc * (nb - self.v)
        if self.t_hit is not None and t - self.t_hit > p["settle_delay"] + p["settle_time"]:
            # set: only rigid motion survives, and rolling/sliding dies out
            # quickly (plasticine / soft metal does not keep rolling)
            if np.linalg.norm(vm) < 0.6:
                self.v = (vr * 0.9 + self.v * 0.1) * 0.88
            if not self.frozen:
                # the material has set: its current shape becomes the rest
                # shape (no residual elastic stress -> no slow spring-back)
                self._adopt_current_shape()
                self.frozen = True
        xprev = self.x.copy()
        x = self.x + self.v * dt
        ncont = 0
        for it in range(iters):
            self._shape_match(x, p["alpha"], p["beta"])
            if p["rigid"] > 0:
                self._rigid_match(x, p["rigid"])
            if p["rigid"] < 1:
                self._volume(x)
            self._collide_nodes(x, world, t)
            ncont = self._collide(x, xprev, world, t, p["friction"])
        self._plastic(x)
        self.v = (x - xprev) / dt
        self.x = x
        # contact: no bounce. Kill separating velocity created by push-out.
        if ncont:
            vmn = self.v.mean(0)
            nbar = self.last_contact_n.mean(0)
            ln = np.linalg.norm(nbar)
            if ln > 0.2:
                nbar /= ln
                vb = vmn @ nbar
                if vb > 0:
                    self.v -= vb * nbar
            self.impact = max(self.impact, float(max(0.0, -(v_pre @ nbar if ln > 0.2 else v_pre[2]))))
        self.contact_frac = ncont / len(self.emb_c[0])
        if ncont and self.t_hit is None:
            self.t_hit = t
        # sleep: once slow and in contact, bleed off remaining motion fast
        spd = np.linalg.norm(self.v, axis=1).max()
        if ncont and spd < p["sleep_speed"]:
            self.sleep += 1
        else:
            self.sleep = 0
        if self.sleep > self.p["sleep_after"]:
            self.v *= 0.5
