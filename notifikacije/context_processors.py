def obavijesti(request):
    """Broj nepročitanih obavijesti za zvonce u gornjoj traci."""
    korisnik = getattr(request, "user", None)
    if korisnik is None or not korisnik.is_authenticated:
        return {}
    return {"broj_neprocitanih": korisnik.notifikacije.filter(procitano=False).count()}
