# VAFAB Miljö för Home Assistant

Visar nästa sophämtning från VAFAB Miljö. Bygger på biblioteket [VafabApi](https://github.com/APayerl/VafabApi) (inofficiellt, reverse-engineerat API – kan sluta fungera utan förvarning).

## Installation

1. Kopiera `custom_components/vafab` till `config/custom_components/` (eller lägg till repot i HACS som custom repository).
2. Starta om Home Assistant.
3. *Inställningar → Enheter & tjänster → Lägg till integration → VAFAB Miljö*.

## Flera adresser

Lägg till integrationen en gång per adress. Varje adress blir en egen enhet med egna sensorer. Samma byggnad kan inte läggas till två gånger.

## Entiteter (per adress)

- En datumsensor per aktiv tjänst (t.ex. restavfall, matavfall) med attribut för frekvens, kärlstorlek m.m.
- `Nästa hämtning` – närmaste kommande hämtning oavsett tjänst, med attributet `services` som listar vilka tjänster som hämtas den dagen.

Hämtning sker högst var 2:a dag och minst var 4:e dag (slumpat intervall). Senast hämtade data och nästa planerade hämtning sparas, så en omstart av Home Assistant inte gör ett onödigt anrop. När ett sparat hämtningsdatum har passerat hämtas ny data inom 10 minuter (slumpat). Misslyckas ett anrop görs nya försök efter 1, 2, 5, 15 och 30 minuter, därefter varje timme tills det lyckas.

## Rådata (`raw_value`)

Varje tjänstesensor har attributet `raw_value` med texten exakt som VAFAB levererar den. Är värdet inte ett datum (t.ex. slamtömning, som kan vara `v8 Feb 2027`) blir sensorns tillstånd `unknown`, men `raw_value` finns kvar så att du kan tolka den själv, till exempel i en template-sensor. `Nästa hämtning` har `raw_values` med rådata för alla tjänster.
