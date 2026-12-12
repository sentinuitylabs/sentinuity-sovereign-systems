HISTORICAL FRAMEWORK - UNSUPPORTED. These launchers belong to the Windows-era framework and are not part of the
SL100 research preview. Do not configure real credentials or private keys. See LEGACY_SCOPE.md and docs/SL100_SETUP.md.

Replace only launch\Launch_Sentinuity.bat.

Fix:
- uses the absolute built-in Windows PowerShell path, so PATH cannot break it;
- bounded 30-second gateway cleanup;
- no GOTO labels;
- starts gateway and then continues the launcher.
