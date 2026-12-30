"""
Arma el horario sin que una sección ni un docente queden en dos lugares a la vez.

Método: cada tramo entre recesos se divide en lugares de 90 minutos y, si sobra, uno de 45. Primero se colocan las clases de
90 y luego las de 45. Si una no cabe, se intercambian en cadena las clases de dos horas: la cadena sigue por cada sección y
docente afectado, así que un cambio nunca crea un choque. Una clase de 90 que se puede partir solo se parte si hace falta.
Después, los mismos intercambios respetan las horas que un docente no puede, reparten las asignaturas en la semana y
quitan huecos.
"""
import math
import random
import time
from collections import Counter, defaultdict

SEGUIDOS, PARTIBLE, SENCILLA = "seguidos", "partible", "sencilla"
VETO, REPETIDA, HUECO = 20, 10, 1  # Cuánto pesa cada defecto


class Clase:
    __slots__ = ("sec", "asig", "doc", "largo", "partible", "fija", "t", "partida")

    def __init__(self, sec, asig, doc, largo, partible=False, fija=False, partida=False):
        self.sec, self.asig, self.doc, self.largo, self.partible = sec, asig, doc, largo, partible
        self.fija, self.partida, self.t = fija, partida, None


def repartir(bloques, modo):
    """[largos] de las clases de una asignatura: 5 bloques de 90 son 2 + 2 + 1."""
    return [1] * bloques if modo == SENCILLA else [2] * (bloques // 2) + [1] * (bloques % 2)


class Motor:
    """
    tramos: por día, los bloques entre recesos: [[3, 3], ...]. Una clase de 90 no cruza un receso.
    cargas: [(seccion, asignatura, docente, bloques, modo)]
    no_puede: {docente: {(dia, bloque)}}
    fijas: [(seccion, asignatura, docente, largo, dia, bloque)], que no se mueven y ya cuentan en las cargas.
    """

    def __init__(self, tramos, cargas, no_puede=None, fijas=(), semilla=0):
        self.azar = random.Random(semilla)
        self.dias = [sum(partes) for partes in tramos]
        self.lugar = [(d, b) for d, n in enumerate(self.dias) for b in range(n)]  # t -> (día, bloque)
        self.t_de = {l: t for t, l in enumerate(self.lugar)}
        self.pares, self.par_de = [], {}
        for d, partes in enumerate(tramos):
            b = 0
            for n in partes:
                for i in range(0, n - 1, 2):
                    par = self.t_de[d, b + i], self.t_de[d, b + i + 1]
                    self.pares.append(par)
                    self.par_de[par[0]] = self.par_de[par[1]] = par
                b += n
        self.veto = {(doc, self.t_de[l]) for doc, ls in (no_puede or {}).items() for l in ls if l in self.t_de}
        self.en = {}  # {("s", sección, t) o ("d", docente, t): clase}
        self.clases, puestas = [], Counter()
        self.choque_fijo = None
        for sec, asig, doc, largo, dia, ini in fijas:
            for b in range(ini, ini + largo):  # Dos de 45 inmóviles: así da igual dónde empiece
                c = Clase(sec, asig, doc, 1, fija=True)
                t = self.t_de.get((dia, b))
                if t is None or not self._libre(c, t):
                    self.choque_fijo = c
                    return
                self._poner(c, t)
                self.clases.append(c)
            puestas[sec, asig] += largo
        for sec, asig, doc, bloques, modo in cargas:
            for largo in repartir(max(0, bloques - puestas[sec, asig]), modo):
                self.clases.append(Clase(sec, asig, doc, largo, modo == PARTIBLE and largo == 2))
        self._partir_sobrantes()
        self.pasos, self.malas = 0, []

    # --- partir ---
    def _partir(self, c):
        """Una clase de 90 pasa a dos de 45, en el mismo lugar si ya lo tenía."""
        t = c.t
        if t is not None:
            self._quitar(c)
        self.clases.remove(c)
        nuevas = [Clase(c.sec, c.asig, c.doc, 1, partida=True) for _ in range(2)]
        self.clases += nuevas
        if t is not None:
            for i, n in enumerate(nuevas):
                self._poner(n, t + i)
        return nuevas

    def _partir_sobrantes(self):
        """Parte las clases de 90 que no caben en la semana de una sección o de un docente."""
        while True:
            n = Counter(k for c in self.clases if c.largo == 2 for k in (("s", c.sec), ("d", c.doc)) if k[1] is not None)
            sobra = {k for k, v in n.items() if v > len(self.pares)}
            libres = [c for c in self.clases if c.partible and c.largo == 2 and (("s", c.sec) in sobra or ("d", c.doc) in sobra)]
            if not libres:
                return
            dobles = Counter((c.sec, c.asig) for c in self.clases if c.largo == 2)
            self._partir(max(libres, key=lambda c: ((("s", c.sec) in sobra) + (("d", c.doc) in sobra), dobles[c.sec, c.asig],
                                                    self.azar.random())))

    # --- colocar ---
    def _claves(self, c, t):
        return (("s", c.sec, t),) if c.doc is None else (("s", c.sec, t), ("d", c.doc, t))

    def _poner(self, c, t):
        c.t = t
        for i in range(c.largo):
            for k in self._claves(c, t + i):
                self.en[k] = c

    def _quitar(self, c):
        for i in range(c.largo):
            for k in self._claves(c, c.t + i):
                del self.en[k]
        c.t = None

    def _libre(self, c, t):
        return not any(k in self.en for i in range(c.largo) for k in self._claves(c, t + i))

    def _cadena(self, inicio, m):
        """
        Clases que se mueven juntas al intercambiar las horas de m ({t: t'}). Devuelve (clases, None), o (None, clase)
        con la que lo impide: una fija, o una de 90 que quedaría cortada.
        """
        grupo, cola, en = set(inicio), list(inicio), self.en
        while cola:
            c = cola.pop()
            if c.fija or c.largo == 2 and (c.t not in m or c.t + 1 not in m or m[c.t + 1] != m[c.t] + 1):
                return None, c
            for i in range(c.largo):
                for k in self._claves(c, m[c.t + i]):
                    o = en.get(k)
                    if o is not None and o not in grupo:
                        grupo.add(o)
                        cola.append(o)
        return grupo, None

    def _mover(self, grupo, m):
        lugares = [(c, m[c.t]) for c in grupo]
        for c in grupo:
            self._quitar(c)
        for c, t in lugares:
            self._poner(c, t)

    def _meter(self, c):
        """Coloca c; si no hay una hora libre para su sección y su docente, la abre con una cadena. Devuelve si pudo y la que estorbó."""
        r = self.azar
        sitios = [p[0] for p in self.pares] if c.largo == 2 else range(len(self.lugar))
        solo = Clase(c.sec, None, None, c.largo)
        de_sec = [t for t in sitios if self._libre(solo, t)]
        buenos = [t for t in de_sec if self._libre(c, t)]
        if buenos:
            r.shuffle(buenos)
            self._poner(c, min(buenos, key=lambda t: (c.doc, t) in self.veto))
            return True, None
        de_doc = [t for t in sitios if not any(("d", c.doc, t + i) in self.en for i in range(c.largo))]
        r.shuffle(de_sec)
        r.shuffle(de_doc)
        estorba = None
        for a in de_sec:
            for b in de_doc:
                m = {}
                for i in range(c.largo):
                    m[a + i], m[b + i] = b + i, a + i
                inicio = {self.en["d", c.doc, a + i] for i in range(c.largo) if ("d", c.doc, a + i) in self.en}
                grupo, freno = self._cadena(inicio, m)
                if grupo is None:
                    if freno.partible and (estorba is None or r.random() < .2):
                        estorba = freno
                elif not any(o.sec == c.sec for o in grupo):
                    self._mover(grupo, m)
                    self._poner(c, a)
                    return True, None
        return False, estorba

    # --- defectos ---
    def _topes(self):
        n = Counter((c.sec, c.asig) for c in self.clases)
        self.tope = {k: -(-v // len(self.dias)) for k, v in n.items()}
        self.por_dia = Counter((c.sec, c.asig, self.lugar[c.t][0]) for c in self.clases if c.t is not None)

    def _huecos_dia(self, doc, d):
        ini, total = self.t_de[d, 0] if self.dias[d] else 0, self.dias[d]
        con = [b for b in range(total) if ("d", doc, ini + b) in self.en]
        return con[-1] - con[0] + 1 - len(con) if con else 0

    def huecos(self):
        """{docente: bloques libres entre dos clases del mismo día}"""
        docs = {c.doc for c in self.clases} - {None}
        return {doc: sum(self._huecos_dia(doc, d) for d in range(len(self.dias))) for doc in docs}

    def vetadas(self):
        """Clases puestas en una hora que el docente no puede."""
        return [c for c in self.clases if c.t is not None and any((c.doc, c.t + i) in self.veto for i in range(c.largo))]

    def repetidas(self):
        """[(sección, asignatura, día)] con más clases de las que tocan ese día."""
        self._topes()
        return [k for k, n in self.por_dia.items() if n > self.tope[k[:2]]]

    def _con_defectos(self):
        """Clases que conviene mover primero."""
        malas = {c for c in self.vetadas() if not c.fija}
        return list(malas) + [c for c in self.moviles if c not in malas and
                              self.por_dia[c.sec, c.asig, self.lugar[c.t][0]] > self.tope[c.sec, c.asig]]

    def _ceder(self):
        """Parte una clase de 90 de la sección o del docente con problemas, si alguna se puede partir."""
        docs, secs = {c.doc for c in self.malas}, {c.sec for c in self.malas}
        libres = [c for c in self.malas if c.partible] or [c for c in self.moviles if c.partible and (c.doc in docs or c.sec in secs)]
        if libres:
            self._partir(self.azar.choice(libres))
            self.moviles = [c for c in self.clases if not c.fija]
            self._topes()
            self.malas = self._con_defectos()
        return bool(libres)

    def graves_ahora(self):
        self._topes()
        return VETO * sum((c.doc, c.t + i) in self.veto for c in self.clases for i in range(c.largo)) + \
            REPETIDA * sum(max(0, n - self.tope[k[:2]]) for k, n in self.por_dia.items())

    def _defectos(self, claves, docs):
        tope, por_dia = self.tope, self.por_dia
        return (REPETIDA * sum(max(0, por_dia[k] - tope[k[:2]]) for k in claves),
                HUECO * sum(self._huecos_dia(*k) for k in docs))

    def _intercambio(self):
        """Un cambio al azar: (clases, {t: t'}), o None."""
        r = self.azar
        c = r.choice(self.malas) if self.malas and r.random() < .3 else r.choice(self.moviles)
        if c.largo == 1:
            otro = r.randrange(len(self.lugar))
            if otro != c.t:
                m = {c.t: otro, otro: c.t}
                grupo, _ = self._cadena((c,), m)
                if grupo:
                    return grupo, m
            if c.t not in self.par_de:
                return None
        a, b = self.par_de[c.t], r.choice(self.pares)
        if a == b:
            return None
        m = {a[0]: b[0], a[1]: b[1], b[0]: a[0], b[1]: a[1]}
        grupo, _ = self._cadena((c,), m)
        return (grupo, m) if grupo else None

    def _probar(self, calor):
        """Hace un cambio al azar y lo deshace si empeora demasiado. Devuelve cuánto cambiaron los defectos graves."""
        cambio = self._intercambio()
        if not cambio:
            return 0
        grupo, m = cambio
        dia, veto = self.lugar, self.veto
        dias = {dia[t][0] for t in m}
        claves = {(c.sec, c.asig, d) for c in grupo for d in dias} if len(dias) > 1 else ()
        docs = {(c.doc, d) for c in grupo for d in dias if c.doc is not None}

        def vetos():
            return VETO * sum((c.doc, c.t + i) in veto for c in grupo for i in range(c.largo)) if veto else 0
        g0, h0 = self._defectos(claves, docs)
        g0 += vetos()
        antes = [(c, dia[c.t][0]) for c in grupo]
        self._mover(grupo, m)
        for c, d in antes:
            self.por_dia[c.sec, c.asig, d] -= 1
            self.por_dia[c.sec, c.asig, dia[c.t][0]] += 1
        g1, h1 = self._defectos(claves, docs)
        g1 += vetos()
        delta = g1 + h1 - g0 - h0
        if delta <= 0 or calor and self.azar.random() < math.exp(-delta / calor):
            return g1 - g0
        antes = [(c, dia[c.t][0]) for c in grupo]
        self._mover(grupo, m)
        for c, d in antes:
            self.por_dia[c.sec, c.asig, d] -= 1
            self.por_dia[c.sec, c.asig, dia[c.t][0]] += 1
        return 0

    # --- buscar ---
    def resolver(self, segundos=20, avisar=None):
        """
        True si todas las clases quedaron colocadas y nadie da clase en una hora que no puede. Las repetidas en un mismo día
        se evitan hasta donde alcance el tiempo. avisar(avance de 0 a 1) puede devolver False para detenerlo.
        """
        fin, inicio = time.monotonic() + segundos, time.monotonic()
        if self.choque_fijo:
            return False

        def seguir(avance):
            return time.monotonic() < fin and not (avisar and avisar(avance) is False)
        pend = [c for c in self.clases if c.t is None]
        self.azar.shuffle(pend)
        pend.sort(key=lambda c: c.largo)
        self.total, intentos = len(pend), Counter()
        self._topes()
        while pend:
            c = pend.pop()
            bien, estorba = self._meter(c)
            self.pasos += 1
            if bien:
                continue
            if not seguir(.5 * (1 - len(pend) / self.total)):
                pend.append(c)
                break
            intentos[c.sec, c.asig] += 1
            pend.insert(self.azar.randrange(len(pend) + 1), c)
            if intentos[c.sec, c.asig] % 8 == 0:  # Ya se removió bastante: se parte la clase de 90 que lo impide
                if c.partible:
                    pend.remove(c)
                    pend += self._partir(c)
                    continue
                if estorba:
                    self._partir(estorba)
                    continue
            self.moviles = [x for x in self.clases if x.t is not None and not x.fija]
            self._topes()
            for _ in range(20 if self.moviles else 0):
                self._probar(8)
        self.sin_lugar = pend
        if pend:
            return False
        self._topes()
        self.moviles = [c for c in self.clases if not c.fija]
        graves = self.graves_ahora()
        limite = inicio + segundos
        arranque = time.monotonic()
        vuelta, duracion = arranque, max(.5, min(2.5, segundos / 8))
        while self.moviles and graves > 0:
            avance = (time.monotonic() - arranque) / max(.01, limite - arranque)
            if not seguir(.5 + .4 * min(1, avance)):
                break
            self.malas = self._con_defectos()
            if time.monotonic() - vuelta > duracion:  # No salió: se parte una clase de 90 de quien estorba y se vuelve a remover
                vuelta = time.monotonic()
                if self._ceder():
                    graves = self.graves_ahora()
            calor = max(.8, 5 * (1 - 1.5 * (time.monotonic() - vuelta) / duracion))
            for _ in range(200):
                graves += self._probar(calor)
                self.pasos += 1
                if graves <= 0:
                    break
        self.graves, self.malas = graves, []
        return not self.vetadas()

    def mejorar(self, segundos=5, avisar=None):
        """Quita huecos de los docentes sin empeorar lo demás. Devuelve cuántos quedan."""
        fin = time.monotonic() + segundos
        while self.moviles and time.monotonic() < fin and sum(self.huecos().values()):
            for _ in range(300):
                self._probar(0)
            if avisar and avisar(.9 + .1 * (1 - (fin - time.monotonic()) / segundos)) is False:
                break
        return sum(self.huecos().values())
