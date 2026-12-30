from . import diagnosis, medication, surgery
from .common import COMMON
from .extract import EXTRACT
from .assess import ASSESS

SPECIALTIES = {"diagnosis": diagnosis, "surgery": surgery, "medication": medication}
EXTRACT_PROMPTS = {k: "\n\n".join((COMMON, EXTRACT, v.EXTRACT)) for k, v in SPECIALTIES.items()}
ASSESS_PROMPTS = {k: "\n\n".join((COMMON, ASSESS, v.ASSESS)) for k, v in SPECIALTIES.items()}
