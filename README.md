# Goviro pentru Home Assistant

[![Buy Me a Coffee](https://img.shields.io/badge/Buy%20me%20a%20coffee-support-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/razvanr1)
[![Revolut](https://img.shields.io/badge/Revolut-support-191C1F?logo=revolut&logoColor=white)](https://revolut.me/mirceah6ec)

Activitățile tale din aplicația Goviro (bicicletă, alergare, mers, drumeție, antrenamente acasă), în Home Assistant:

- o pagină Goviro în bara laterală, cu săptămâna, luna, anul, seria și lista activităților
- senzori pentru ultima activitate și pentru totaluri
- un calendar cu fiecare activitate
- evenimentul „Activitate încheiată”, pentru automatizări

Traseul și locul nu ajung în Home Assistant.

## Instalare

[![Deschide în Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=RazvanR1&repository=goviro-home-assistant&category=integration)

Sau de mână:

**Home Assistant 2026.11 sau mai nou:** deschide Setări, Marketplace, apasă „Add from link”, scrie `RazvanR1/goviro-home-assistant`, apoi instalează.

**Versiuni mai vechi, cu HACS:** în HACS deschide meniul din dreapta sus, „Custom repositories”, scrie `RazvanR1/goviro-home-assistant` și alege tipul „Integration”, apoi descarcă.

La sfârșit repornește Home Assistant.

## Legare

Setări, Dispozitive și servicii, „Adaugă integrare”, Goviro. Alege una dintre variante:

- **Cu contul Goviro:** emailul și parola din aplicație (Goviro 3.11 sau mai nou). Parola nu se păstrează. Activitățile noi apar în cel mult 5 minute.
- **Cu telefonul:** scanezi un cod QR din aplicație (Goviro 3.10 sau mai nou). Datele vin direct de pe telefon și vezi și activitatea în desfășurare.

## Exemplu de automatizare

Schimbă numele entității cu al tău.

```yaml
triggers:
  - trigger: state
    entity_id: event.goviro_activitate_incheiata
    not_from: unavailable
actions:
  - action: notify.persistent_notification
    data:
      message: >
        {{ trigger.to_state.attributes.title }}:
        {{ trigger.to_state.attributes.distance_km }} km
```
