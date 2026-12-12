# Local authored combat catalog (synthetic story play)

The normal web launcher and worker accept an optional --combat-catalog PATH.
Use a trusted local JSON file outside the repository. This is a synthetic
rehearsal feature, not a live Notion import or permission to expose secrets
through the shared Astra bridge. No additional inference stage is added.

Example structure (illustrative names, not an installed world):

```json
{
  "scope": "synthetic",
  "encounters": [
    {
      "actor": "Diagnostic traveler",
      "target": "Guard",
      "location": "river_station",
      "actions": [
        "Применяю Огненную дугу против Guard"
      ],
      "exchange": {
        "attack": "Огненная дуга",
        "defense": "щит",
        "source": "fixture:reviewed-collision",
        "attack_source": "fixture:attack-profile",
        "defense_source": "fixture:guard-profile",
        "cue_kind": "visible_arc",
        "cue": "Видимая дуга приближается.",
        "defended": {
          "result": "blocked",
          "visible": "Щит остановил дугу."
        },
        "declined": {
          "result": "contact",
          "visible": "Дуга коснулась цели."
        }
      },
      "witnesses": []
    }
  ]
}
```

The exact actor, location, technique IDs and profile sources must already exist in the native save. The catalog does not grant abilities, create actors, set stock or infer injuries. Commands are complete explicit strings, normalized for case, spaces and a trailing period. Alternatives use `ability`, `source`, `contact`; a contact may include an explicitly authored `injury`. Declining requires a separate authored contact. Existing training commands remain reserved. Pending jobs retain the original data through the existing job policy. A different catalog requires finishing or cancelling the pending job before changing configuration. Do not use this with private canon on the shared bridge.


## Natural Russian action forms

An encounter may also define optional `intent` data. Complete exact commands remain compatible; `actions` may be empty when forms are supplied. Example (aliases for the illustrative attack ID and exact target above):

```json
{"technique":["огненную дугу"],"instrument":["огненной дугой"],"target":["стража"],"against":["стража"],"subject":["Эд","Эдвард"]}
```

This supports e.g. «Я выпускаю огненную дугу в стража», «Эд применяет огненную дугу против стража», «Атакую стража огненной дугой». Supply grammatical forms once, not every sentence. The parser recognizes a bounded set of positive action verbs, full single clauses only; it is not unrestricted natural language inference. Questions, negation, compound actions, other subjects, missing targets and ambiguous aliases do not automatically execute a physical exchange. The original GM path handles nonmatches. Forms are literal words, never regular expressions. The actual original profile and encounter source remain authoritative.
