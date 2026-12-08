# Verified query / evaluation layer
#
# The 64+ golden SQL files under ../../golden_queries remain the verified SQL
# artefacts. They are NO LONGER the primary business-rule source — that is
# config/semantic/.
#
# Runtime loading: app.verified.load_verified_cases() wraps each golden file
# and links it to a semantic metric when listed in metrics/*.yaml verified_goldens.
#
# Future: optional YAML sidecars per case (expected result shapes, fixtures).
# Do not add golden_65+ for paraphrases — extend the semantic metric synonyms instead.
