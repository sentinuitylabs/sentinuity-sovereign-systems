# Provenance — public files vs the tested host build

Tested candidate tree digest (treedigest.source_digest): `2ab7f171dbda25706e5e8b887691590c7fd2f17f3a347edb3eb03cf4cf59abcc`
Engine in that tree (not included here): `b2c0807485f3251d4d5292deba6f7e1097359625363d8bd10baf52429c0a4ac6`
Fixed paper launcher (not included here): `c4d63c0f55d28e274678185e1491886e134e27122ead9cda585e48c1f0468888`
R5 candidate zip: `875439d76ef2f4ed69c27ecc5343ff43f20855589a00d7f6dbba468d1eb94958` · R4 candidate zip: `e728b9f078e22c4ac7bf12afc4344307f326fbd65ec3a87767624b30f239f98e`

| Public file | sha256 | Origin | Identical to origin |
| --- | --- | --- | --- |
| `services/evidence_outbox.py` | `d518716ba2822a972efb416a55356c6f66237f21e8a69a5c11ca7ac86414ae1d` | tested tree services/evidence_outbox.py | yes |
| `services/exit_quote_gate.py` | `38585bd10dfa9d25226b797ebfada012fe1ff363707d1d93a4a9f906e38cf154` | tested tree services/exit_quote_gate.py | yes |
| `tools/evidence_reconcile.py` | `b9b5aa692ccb85fdb730e5fe06344c06fb03e7d36dddf8f6ae89e74311f8146d` | tested tree candidate_tools/evidence_reconcile.py | yes |
| `prototypes/compat_scan/compat_scan.py` | `91af0935746c9517144957fc052628ea7745d6931bf4097745565321bfbdf5b9` | R5 zip prototypes/compat_scan | yes |
| `prototypes/compat_scan/test_compat_scan.py` | `1c5cd7d22faba35dec1e2133007928fbfa7394212b9afa91863abc0c00976df0` | R5 zip prototypes/compat_scan | yes |
| `prototypes/substrate_heatmap/substrate_heatmap.py` | `e811b2a2fa7227b1b0e06b518390a46797357d4df1e03a124937d1658ac6a785` | R5 zip prototypes/substrate_heatmap | yes |
| `prototypes/substrate_heatmap/make_fixture.py` | `1f5408ddb2aa6cbc7049b531a3a1f2f42d7760b2ddcc8952539a4e7bf0feac23` | R5 zip prototypes/substrate_heatmap | yes |
| `prototypes/public_setup_register/schema.sql` | `71abdef671a3850dfa3923a16ec04d14e1aa32e43221665d55151a1157560b5e` | R5 zip prototypes/public_setup_register | yes |
| `prototypes/public_setup_register/test_schema.py` | `45b613a0c8ce794203b26a76b9ef9cbe11504968a8bc8ed90fa6065b2708909e` | R5 zip prototypes/public_setup_register | yes |
| `prototypes/installer_preflight/sentinuity_setup.py` | `cb7be63432253838bd8ddecb0a83df30d5820c984c42209f995c9291a007351f` | Offline Branches R3 3_installer + R5_installer_payload_binding.diff | yes |
| `prototypes/compat_scan/fixtures/*.json` (9) | see SHA256SUMS | R5 zip prototypes/compat_scan/fixtures | yes (diff -r clean) |

All other files are new in this candidate.
