// Forma za novu posjetu: dodavanje/uklanjanje gostiju i otvaranje polja sekcije.
(function () {
  const forma = document.getElementById("forma-posjete");
  if (!forma) return;

  // --- Gosti ---------------------------------------------------------------
  const lista = document.getElementById("gosti");
  const sablon = document.getElementById("gost-sablon");
  const ukupno = forma.querySelector('input[name="gosti-TOTAL_FORMS"]');

  document.getElementById("dodaj-gosta").addEventListener("click", () => {
    const broj = parseInt(ukupno.value, 10);
    const html = sablon.innerHTML.replace(/__prefix__/g, broj);
    lista.insertAdjacentHTML("beforeend", html);
    ukupno.value = broj + 1;
    lista.lastElementChild.querySelector('input[type="text"]').focus();
  });

  lista.addEventListener("click", (e) => {
    const dugme = e.target.closest(".ukloni-gosta");
    if (!dugme) return;
    const gost = dugme.closest(".gost");
    // Red se ne brise iz DOM-a (pokvarilo bi numeraciju), nego se oznaci za brisanje.
    gost.querySelector('input[name$="-DELETE"]').checked = true;
    gost.classList.add("d-none");
  });

  // --- Sekcije -------------------------------------------------------------
  const dolazak = forma.querySelector('input[name="datum_dolaska"]');

  // "2026-12-03T08:00" pomjereno za zadani broj sati, u istom formatu.
  function pomjeri(vrijednost, sati) {
    const d = new Date(vrijednost);
    d.setHours(d.getHours() + sati);
    const dv = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${dv(d.getMonth() + 1)}-${dv(d.getDate())}T${dv(d.getHours())}:${dv(d.getMinutes())}`;
  }

  forma.querySelectorAll("[data-sekcija-prekidac]").forEach((prekidac) => {
    prekidac.addEventListener("change", () => {
      const blok = prekidac.closest(".sekcija-blok");
      const detalji = blok.querySelector(".sekcija-detalji");
      detalji.classList.toggle("d-none", !prekidac.checked);
      if (!prekidac.checked || !dolazak.value) return;

      // Prijedlog roka: dan prije dolaska do samog dolaska. Admin ga moze promijeniti.
      const od = detalji.querySelector('input[name$="-rok_od"]');
      const doo = detalji.querySelector('input[name$="-rok_do"]');
      if (!doo.value) doo.value = dolazak.value;
      if (!od.value) od.value = pomjeri(dolazak.value, -24);
    });
  });
})();
