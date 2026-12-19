# Glossary

| Istilah       | Arti                                                                                                        |
| ------------- | ----------------------------------------------------------------------------------------------------------- |
| SPBE          | Stasiun Pengisian Bulk Elpiji: tempat LPG bulk diisi ke tabung                                              |
| Skid tank     | Truk tangki LPG bulk yang mengirim ke SPBE (alur **RECEIVING**)                                             |
| Truk agen     | Truk agen LPG yang mengambil tabung terisi (alur **DISPATCH**)                                              |
| AMT           | Awak Mobil Tangki (sopir/kru skid tank)                                                                     |
| SPA           | Dokumen surat jalan skid tank (dasar penerimaan)                                                            |
| LO            | Loading Order: dasar penyaluran ke agen (jumlah tabung)                                                     |
| DO, SPP, BPPK | Dokumen lain; ditangani generik sebagai `document_type`                                                     |
| Manual gate   | SPA/LO yang dibuat di gate (bukan dari cloud), wajib alasan                                                 |
| Bentrok       | Nomor SPA/LO yang juga hidup di SPBE lain; cloud menandai `conflict`                                        |
| APD           | Alat Pelindung Diri                                                                                         |
| GR / GI       | Good Received / Good Issue: transaksi penerimaan / penyaluran                                               |
| Gate keeper   | Petugas pos gate, memakai tablet                                                                            |
| Visit         | Satu sesi kendaraan dari gate-in sampai gate-out                                                            |
| Lane          | Satu lajur gate (punya kamera dan antena RFID; palang dan loop bisa dipakai bersama lajur IN/OUT satu gate) |
