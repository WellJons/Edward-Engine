# Private regional news and native individual response

**Status:** integrated in GitHub `main`, synthetic-only pending native/real-model qualification.

## Reused upstream systems

- Concordia Deep Time `polity_crises`: generates actual famine/unrest observations
  for a polity. We do not add a competing regional economy or second clock.
- `MacroBinding.dispatch_polity_crisis`: dispatches a historical report only
  on a trusted, explicitly authorized sender/channel.
- Concordia `Transport` / `rolling_digest` / `NoticeBinding`: maintains
  delivery, delay, mapped recipients and their own received observations.
- Native Adventure `StoryDirector`, HOT/WARM actor, original resolver and
  roster memory: the *actor*, not the assistant's prewritten script, chooses
  its next behavior using the personally received report and its own goal.
- `adventure_agenda.discover` / `run_reviewed_sequence`: exposes reviewed
  candidates while retaining the human player's action boundary.

## Safeguards

1. A private region bookkeeping receipt alone creates no knowledge.
   `adventure_regional_response.opportunities` recognizes only the exact
   historical-crisis report shape in an individual recipient's actual
   **delivered** rolling digest; unrelated mail and undelivered notices do
   not qualify.
2. Only a living HOT or WARM non-player NPC with an available native entity
   may react. A COLD NPC cannot spontaneously acquire an active personal
   brain from a report, and other actors are not silently informed.
3. A claimed crisis is **not established as present truth**. A reviewed
   observation explicitly includes sender, historical timestamp and the
   warning that the character did not witness the event.
4. Only the original native actor/resolver can choose and carry out the
   next candidate action. The director does not prescribe obedience, fear,
   a battle, an agreement or a particular political decision.
5. The candidate fork marks one report as considered to prevent repeated
   reactions to the same delivery. Rejecting that candidate keeps the
   original checkpoint and therefore does not consume the report.
6. No publication is performed and no player action is invented.
   `stage_autonomous` and the existing independent review remain mandatory.

## Memory and character continuity

`relevant_developments` uses each actor's existing Concordia associative
memory. Among latest reviewed interpretations **per topic**, it selects
contextually similar personal developments from actual cues, then protects
one outstanding commitment if a slot remains. An earlier belief that has
already been replaced cannot return by accidentally winning an older
similarity query. No second profile, universal memory, generated secret or
personality rewrite is introduced.

## Tests

- `python -m unittest discover -s tests -p test_adventure_regional_response.py -v`
  and `test_adventure_emotional_recall.py`: dependency-free contract tests.
- `EDWARD_REQUIRE_REGIONAL_RESPONSE=1 python -m unittest discover -s tests -p test_adventure_regional_response_native.py -v`: optional pinned
  native fixture qualification, not a real-model story run.
- Existing `test_native_turn_review.py` and `test_adventure_emotions.py` remain
  regression suites for human-control boundaries and emotional roster recall.

**Still open:** actual person-to-person courier confirmation in historical
regions, canonical mapping of states and scene time, durable mail older than
32 retained reports, independent semantic decision review with real local
models, and true long-run geopolitical motives. These capabilities are
not marked production-ready merely because the adapters exist in `main`.
