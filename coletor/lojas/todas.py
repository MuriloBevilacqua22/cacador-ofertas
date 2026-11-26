"""Importa todos os adaptadores para que se registrem em STORES."""
from coletor.lojas import STORES  # noqa: F401
import coletor.lojas.kabum  # noqa: F401,E402
import coletor.lojas.amazon  # noqa: F401,E402
import coletor.lojas.terabyte  # noqa: F401,E402
import coletor.lojas.mercadolivre  # noqa: F401,E402
