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
