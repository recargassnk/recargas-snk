"""Catálogo inicial de RECARGAS SNK, con precios expresados en céntimos."""

TASA_BS = 1120
ROBUX_USUARIO = "Robux por usuario"
ROBUX_INTERNA = "Robux · Recarga interna"

FREE_FIRE = (
    ("110 diamantes", "100 + 10 de bono", 74),
    ("220 diamantes", "", 150),
    ("341 diamantes", "310 + 31 de bono", 227),
    ("451 diamantes", "", 299),
    ("572 diamantes", "520 + 52 de bono", 378),
    ("682 diamantes", "", 452),
    ("792 diamantes", "", 527),
    ("913 diamantes", "", 605),
    ("1.166 diamantes", "1.060 + 106 de bono", 703),
    ("1.507 diamantes", "", 928),
    ("1.738 diamantes", "", 1083),
    ("2.398 diamantes", "2.180 + 218 de bono", 1386),
    ("2.970 diamantes", "", 1756),
    ("3.564 diamantes", "", 2078),
    ("4.796 diamantes", "", 2762),
    ("5.368 diamantes", "", 3142),
    ("6.160 diamantes", "5.600 + 560 de bono", 3611),
    ("12.320 diamantes", "", 7221),
    ("Membresía semanal", "340 diamantes", 215),
    ("Membresía mensual", "1.800 diamantes", 1020),
)

POR_USUARIO = (
    ("100 Robux", "", 102),
    ("200 Robux", "", 197),
    ("400 Robux", "", 387),
    ("500 Robux", "", 462),
    ("800 Robux (18+)", "", 746),
    ("800 Robux (U18)", "", 767),
    ("1.000 Robux", "", 938),
    ("1.500 Robux", "", 1408),
    ("1.700 Robux", "", 1618),
    ("2.000 Robux", "", 1875),
    ("2.500 Robux", "", 2347),
    ("4.500 Robux", "", 4225),
    ("5.000 Robux (U18)", "", 4426),
    ("5.000 Robux (18+)", "", 4690),
)

INTERNA = (
    ("40 Robux", "", 56),
    ("80 Robux", "", 114),
    ("400 Robux", "", 573),
    ("800 Robux", "", 1148),
    ("1.200 Robux", "", 1723),
    ("1.700 Robux", "", 2297),
    ("3.150 Robux", "", 4021),
    ("4.500 Robux", "", 5744),
    ("10.000 Robux", "", 11490),
    ("22.500 Robux", "", 22981),
)


def productos():
    for grupo, paquetes in (
        ("Free Fire", FREE_FIRE), (ROBUX_USUARIO, POR_USUARIO), (ROBUX_INTERNA, INTERNA)
    ):
        for nombre, descripcion, usd in paquetes:
            yield nombre, grupo, descripcion, usd, usd * TASA_BS
