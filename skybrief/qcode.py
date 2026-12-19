"""Tablas del código Q de los NOTAM (ICAO Doc 8126 / Anexo 15), en español.

Un código Q tiene 5 letras: `Q` + TEMA (2 letras) + CONDICIÓN (2 letras), p. ej. `QMRLC`
= MR (pista) + LC (cerrada). Aquí se guarda solo lo que el decodificador usa; un código
que no esté en las tablas se reporta como desconocido en vez de adivinarse.

Cada TEMA lleva una *categoría* (a qué parte de la operación pertenece) y cada CONDICIÓN
un *tipo* (qué clase de cambio describe). El semáforo de riesgo (risk.py) se decide con la
pareja (categoría, tipo), no con el texto en inglés.
"""
from __future__ import annotations

# Categorías de tema
AERODROME, RUNWAY, TAXIWAY, APPROACH, NAVAID, LIGHTING = (
    "aerodrome", "runway", "taxiway", "approach", "navaid", "lighting")
ATC, COMM, AIRSPACE, RESTRICTION, WARNING, OBSTACLE, SERVICES, INFO = (
    "atc", "comm", "airspace", "restriction", "warning", "obstacle", "services", "info")

# Tipos de condición
OK = "ok"              # disponible / operando normal
RESTORED = "restored"  # se restableció o terminó el problema
OUT = "out"            # cerrado, fuera de servicio, no disponible
LIMITED = "limited"    # disponible con limitaciones
HAZARD = "hazard"      # peligro operacional (nieve, aves, obras...)
ACTIVE = "active"      # actividad que ocurrirá o está ocurriendo (zona activada, ejercicio)
CHANGE = "change"      # cambio sin degradación evidente (frecuencia, horario, indicativo)
CANCELLED = "cancelled"
PLAIN = "plain"        # XX: la condición va en lenguaje claro, hay que leer el texto
INFORMATIONAL = "informational"

CATEGORY_ES = {
    AERODROME: "Aeródromo", RUNWAY: "Pista", TAXIWAY: "Calles de rodaje y plataformas",
    APPROACH: "Procedimientos de aproximación/salida", NAVAID: "Radioayudas",
    LIGHTING: "Iluminación", ATC: "Servicios ATS", COMM: "Comunicaciones",
    AIRSPACE: "Estructura del espacio aéreo", RESTRICTION: "Áreas restringidas/peligrosas",
    WARNING: "Avisos de navegación", OBSTACLE: "Obstáculos", SERVICES: "Servicios de aeródromo",
    INFO: "Información administrativa", "unknown": "Sin clasificar",
}

# TEMA -> (descripción en español, categoría)
SUBJECTS: dict[str, tuple[str, str]] = {
    # A: organización del espacio aéreo
    "AA": ("Altitud mínima", AIRSPACE), "AC": ("Zona de control (CTR)", AIRSPACE),
    "AD": ("Zona de identificación de defensa aérea (ADIZ)", AIRSPACE),
    "AE": ("Área de control (CTA)", AIRSPACE), "AF": ("Región de información de vuelo (FIR)", AIRSPACE),
    "AH": ("Área de control superior", AIRSPACE), "AL": ("Nivel de vuelo mínimo utilizable", AIRSPACE),
    "AN": ("Ruta de navegación de área", AIRSPACE), "AO": ("Área de control oceánica", AIRSPACE),
    "AP": ("Punto de notificación", AIRSPACE), "AR": ("Ruta ATS", AIRSPACE),
    "AT": ("Área de control terminal (TMA)", AIRSPACE), "AU": ("Región superior de información de vuelo (UIR)", AIRSPACE),
    "AV": ("Área superior de control (UTA)", AIRSPACE), "AX": ("Intersección", AIRSPACE),
    "AZ": ("Zona de tránsito de aeródromo (ATZ)", AIRSPACE),
    # C: comunicaciones y vigilancia
    "CA": ("Instalación aire-tierra", COMM), "CE": ("Radar de vigilancia en ruta", COMM),
    "CG": ("Aproximación controlada desde tierra (GCA)", COMM), "CL": ("SELCAL", COMM),
    "CM": ("Radar de vigilancia de movimiento en superficie", COMM), "CP": ("Radar de aproximación de precisión (PAR)", COMM),
    "CR": ("Radar de vigilancia de aproximación (SRE)", COMM), "CS": ("Radar secundario (SSR)", COMM),
    "CT": ("Radar de área terminal (TAR)", COMM),
    # F: instalaciones y servicios del aeródromo
    "FA": ("Aeródromo", AERODROME), "FB": ("Medición de eficacia de frenado", SERVICES),
    "FC": ("Medición de techo de nubes", SERVICES), "FD": ("Plataforma de recogida de datos", SERVICES),
    "FE": ("Zona de extinción de incendios", SERVICES), "FF": ("Salvamento y extinción de incendios (SSEI)", SERVICES),
    "FG": ("Control de movimiento en tierra", SERVICES), "FH": ("Zona de apoyo para helicópteros", SERVICES),
    "FL": ("Indicador de dirección de aterrizaje", SERVICES), "FM": ("Oficina meteorológica", SERVICES),
    "FO": ("Dispersión de niebla", SERVICES), "FP": ("Helipuerto", AERODROME),
    "FS": ("Remoción de nieve", SERVICES), "FT": ("Transmisómetro", SERVICES),
    "FU": ("Combustible", SERVICES), "FW": ("Indicador de dirección del viento", SERVICES),
    "FZ": ("Aduana", SERVICES),
    # I: sistemas de aterrizaje por instrumentos
    "ID": ("DME del ILS", NAVAID), "IG": ("Senda de planeo (ILS)", NAVAID), "II": ("Radiobaliza interna (ILS)", NAVAID),
    "IL": ("Localizador (ILS)", NAVAID), "IM": ("Radiobaliza intermedia (ILS)", NAVAID),
    "IN": ("Localizador (no ILS)", NAVAID), "IO": ("Radiobaliza exterior (ILS)", NAVAID),
    "IS": ("ILS categoría I", NAVAID), "IT": ("ILS categoría II", NAVAID), "IU": ("ILS categoría III", NAVAID),
    "IW": ("Sistema de aterrizaje por microondas (MLS)", NAVAID), "IX": ("Localizador exterior (NDB)", NAVAID),
    "IY": ("Localizador intermedio (NDB)", NAVAID),
    # L: iluminación
    "LA": ("Sistema de luces de aproximación", LIGHTING), "LB": ("Faro de aeródromo", LIGHTING),
    "LC": ("Luces de eje de pista", LIGHTING), "LD": ("Luces indicadoras de dirección de aterrizaje", LIGHTING),
    "LE": ("Luces de borde de pista", LIGHTING), "LF": ("Luces de destellos secuenciales", LIGHTING),
    "LG": ("Iluminación controlada por el piloto", LIGHTING), "LH": ("Luces de pista de alta intensidad", LIGHTING),
    "LI": ("Luces de identificación de umbral (REIL)", LIGHTING), "LJ": ("Luces de alineación de pista", LIGHTING),
    "LK": ("Componentes de categoría II de luces de aproximación", LIGHTING),
    "LL": ("Luces de pista de baja intensidad", LIGHTING), "LM": ("Luces de pista de media intensidad", LIGHTING),
    "LP": ("PAPI", LIGHTING), "LR": ("Todas las luces del área de aterrizaje", LIGHTING),
    "LS": ("Luces de zona de parada", LIGHTING), "LT": ("Luces de umbral", LIGHTING), "LV": ("VASIS", LIGHTING),
    "LW": ("Luces de helipuerto", LIGHTING), "LX": ("Luces de eje de calle de rodaje", LIGHTING),
    "LY": ("Luces de borde de calle de rodaje", LIGHTING), "LZ": ("Luces de zona de toma de contacto", LIGHTING),
    # M: área de movimiento y aterrizaje
    "MA": ("Área de movimiento", TAXIWAY), "MB": ("Resistencia del pavimento", RUNWAY),
    "MC": ("Zona libre de obstáculos (clearway)", RUNWAY), "MD": ("Distancias declaradas", RUNWAY),
    "MG": ("Guía de rodaje", TAXIWAY), "MH": ("Equipo de detención de aeronaves", RUNWAY),
    "MK": ("Área de estacionamiento", TAXIWAY), "MM": ("Señalización y marcas de superficie", TAXIWAY),
    "MN": ("Plataforma", TAXIWAY), "MP": ("Posiciones de estacionamiento", TAXIWAY),
    "MR": ("Pista", RUNWAY), "MS": ("Zona de parada", RUNWAY), "MT": ("Umbral", RUNWAY),
    "MU": ("Zona de viraje", TAXIWAY), "MW": ("Franja de pista", RUNWAY),
    "MX": ("Calle de rodaje", TAXIWAY), "MY": ("Calle de salida rápida", TAXIWAY),
    # N: radionavegación
    "NA": ("Todas las radioayudas", NAVAID), "NB": ("NDB", NAVAID), "NC": ("DECCA", NAVAID), "ND": ("DME", NAVAID),
    "NF": ("Radiobaliza en abanico", NAVAID), "NL": ("Localizador", NAVAID), "NM": ("VOR/DME", NAVAID),
    "NN": ("TACAN", NAVAID), "NO": ("OMEGA", NAVAID), "NT": ("VORTAC", NAVAID), "NV": ("VOR", NAVAID),
    "NX": ("Estación radiogoniométrica", NAVAID),
    # O: otros
    "OA": ("Servicio de información aeronáutica", INFO), "OB": ("Obstáculo", OBSTACLE),
    "OE": ("Requisitos de entrada de aeronaves", INFO), "OL": ("Sistema de luces de obstáculos", OBSTACLE),
    "OR": ("Centro de coordinación de salvamento", SERVICES),
    # P: procedimientos
    "PA": ("Llegada normalizada por instrumentos (STAR)", APPROACH), "PB": ("Llegada VFR normalizada", APPROACH),
    "PC": ("Procedimientos de contingencia", APPROACH), "PD": ("Salida normalizada por instrumentos (SID)", APPROACH),
    "PE": ("Salida VFR normalizada", APPROACH), "PF": ("Control de afluencia", ATC),
    "PH": ("Procedimiento de espera", APPROACH), "PI": ("Procedimiento de aproximación por instrumentos", APPROACH),
    "PK": ("Procedimiento de aproximación VFR", APPROACH), "PL": ("Procesamiento de planes de vuelo", ATC),
    "PM": ("Mínimos de operación del aeródromo", APPROACH), "PN": ("Restricciones de ruido", APPROACH),
    "PO": ("Altitud de franqueamiento de obstáculos", APPROACH), "PR": ("Procedimiento de falla de radio", APPROACH),
    "PT": ("Altitud de transición", APPROACH), "PU": ("Procedimiento de aproximación frustrada", APPROACH),
    "PX": ("Altitud mínima de espera", APPROACH), "PZ": ("Procedimiento ADIZ", APPROACH),
    # R: restricciones del espacio aéreo
    "RA": ("Reserva de espacio aéreo", RESTRICTION), "RD": ("Área peligrosa", RESTRICTION),
    "RO": ("Sobrevuelo", RESTRICTION), "RP": ("Área prohibida", RESTRICTION),
    "RR": ("Área restringida", RESTRICTION), "RT": ("Área temporalmente restringida", RESTRICTION),
    # S: servicios ATS y meteorológicos
    "SA": ("ATIS", ATC), "SB": ("Oficina de notificación ATS", ATC), "SC": ("Centro de control de área (ACC)", ATC),
    "SE": ("Servicio de información de vuelo", ATC), "SF": ("Servicio de información de vuelo de aeródromo (AFIS)", ATC),
    "SL": ("Centro de control de afluencia", ATC), "SO": ("Centro de control oceánico", ATC),
    "SP": ("Control de aproximación", ATC), "SS": ("Estación de servicio de vuelo", ATC),
    "ST": ("Torre de control", ATC), "SU": ("Control de área superior (UTA)", ATC), "SV": ("VOLMET", ATC),
    "SY": ("Servicio consultivo superior", ATC),
    # W: avisos de navegación
    "WA": ("Exhibición aérea", WARNING), "WB": ("Acrobacia aérea", WARNING), "WC": ("Globo cautivo o cometa", WARNING),
    "WD": ("Demolición con explosivos", WARNING), "WE": ("Ejercicios", WARNING),
    "WF": ("Reabastecimiento en vuelo", WARNING), "WG": ("Vuelo de planeadores", WARNING),
    "WH": ("Voladuras", WARNING), "WJ": ("Remolque de pancartas o blancos", WARNING),
    "WL": ("Ascenso de globo libre", WARNING), "WM": ("Lanzamiento de misiles, cohetes o disparos", WARNING),
    "WP": ("Paracaidismo", WARNING), "WR": ("Materiales radiactivos o gases tóxicos", WARNING),
    "WS": ("Quema o emisión de gases", WARNING), "WT": ("Movimiento masivo de aeronaves", WARNING),
    "WU": ("Aeronaves no tripuladas (UAS)", WARNING), "WV": ("Vuelos en formación", WARNING),
    "WW": ("Actividad volcánica significativa", WARNING), "WZ": ("Aeromodelismo", WARNING),
}

# CONDICIÓN -> (descripción en español, tipo)
CONDITIONS: dict[str, tuple[str, str]] = {
    # A: disponibilidad
    "AC": ("retirado por mantenimiento", OUT), "AD": ("disponible para operación diurna", OK),
    "AF": ("verificado en vuelo y confiable", OK), "AG": ("operando, verificado solo en tierra", LIMITED),
    "AH": ("cambió el horario de servicio", CHANGE), "AK": ("reanudó la operación normal", RESTORED),
    "AL": ("operativo con las limitaciones ya publicadas", LIMITED), "AM": ("solo operaciones militares", LIMITED),
    "AN": ("disponible para operación nocturna", OK), "AO": ("operativo", OK),
    "AP": ("disponible con autorización previa", LIMITED), "AR": ("disponible a solicitud", LIMITED),
    "AS": ("fuera de servicio", OUT), "AU": ("no disponible", OUT), "AW": ("retirado por completo", OUT),
    "AX": ("se canceló el cierre anunciado antes", RESTORED),
    # C: cambios
    "CA": ("activado", ACTIVE), "CC": ("completado", RESTORED), "CD": ("desactivado", RESTORED),
    "CE": ("instalado/erigido", CHANGE), "CF": ("cambió la frecuencia", CHANGE),
    "CG": ("degradado", LIMITED), "CH": ("modificado", CHANGE), "CI": ("cambió el indicativo", CHANGE),
    "CL": ("realineado", CHANGE), "CM": ("desplazado", CHANGE), "CN": ("cancelado", CANCELLED),
    "CO": ("operando", OK), "CP": ("operando con potencia reducida", LIMITED),
    "CR": ("reemplazado temporalmente", CHANGE), "CS": ("instalado", CHANGE),
    "CT": ("en pruebas, no usar", OUT),
    # H: peligros
    "HA": ("acción de frenado reportada", HAZARD), "HB": ("coeficiente de fricción reportado", HAZARD),
    "HC": ("cubierto de nieve compactada", HAZARD), "HD": ("cubierto de nieve seca", HAZARD),
    "HE": ("cubierto de agua", HAZARD), "HF": ("libre de nieve y hielo", RESTORED),
    "HG": ("corte de césped en curso", HAZARD), "HH": ("peligro por", HAZARD),
    "HI": ("cubierto de hielo", HAZARD), "HJ": ("lanzamiento planificado", ACTIVE),
    "HK": ("migración de aves en curso", HAZARD), "HL": ("limpieza de nieve completada", RESTORED),
    "HM": ("marcado con", CHANGE), "HN": ("cubierto de nieve húmeda o aguanieve", HAZARD),
    "HO": ("oculto por nieve", HAZARD), "HP": ("limpieza de nieve en curso", HAZARD),
    "HQ": ("operación cancelada", CANCELLED), "HR": ("agua estancada", HAZARD),
    "HS": ("esparciendo arena", HAZARD), "HT": ("aproximación solo según el área de señales", LIMITED),
    "HU": ("lanzamiento en curso", ACTIVE), "HV": ("trabajos completados", RESTORED),
    "HW": ("trabajos en curso", HAZARD), "HX": ("concentración de aves", HAZARD),
    "HY": ("bancos de nieve", HAZARD), "HZ": ("surcos de hielo congelado", HAZARD),
    # L: limitaciones
    "LA": ("operando con energía auxiliar", LIMITED), "LB": ("reservado para aeronaves basadas", LIMITED),
    "LC": ("cerrado", OUT), "LD": ("inseguro", OUT), "LE": ("operando sin energía auxiliar", LIMITED),
    "LF": ("interferencia de", LIMITED), "LG": ("operando sin identificación", LIMITED),
    "LH": ("limitado para aeronaves más pesadas que", LIMITED), "LI": ("cerrado a operaciones IFR", OUT),
    "LK": ("operando como luz fija", LIMITED), "LL": ("utilizable solo en largo/ancho reducido", LIMITED),
    "LN": ("cerrado a toda operación nocturna", OUT), "LP": ("prohibido para", LIMITED),
    "LR": ("aeronaves restringidas a pistas y calles de rodaje", LIMITED),
    "LS": ("sujeto a interrupción", LIMITED), "LT": ("limitado a", LIMITED),
    "LV": ("cerrado a operaciones VFR", OUT), "LW": ("tendrá lugar", ACTIVE),
    "LX": ("operando, con precaución", LIMITED),
    # X y especiales
    "XX": ("condición en lenguaje claro (ver texto)", PLAIN),
    "TT": ("NOTAM disparador (aviso de enmienda del AIP)", INFORMATIONAL),
}
