"""Metadatos de paginación comunes a los listados de la API.

Formato (backend/API.md §1): pagina, por_pagina, total_paginas y el total de
elementos con el nombre que use cada listado.
"""
import math


def desplazamiento(pagina, por_pagina):
    return (pagina - 1) * por_pagina


def metadatos(total, pagina, por_pagina):
    return {
        "pagina": pagina,
        "por_pagina": por_pagina,
        "total_paginas": math.ceil(total / por_pagina) if total else 0,
    }
