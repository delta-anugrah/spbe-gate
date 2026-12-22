# Melatih model plat (YOLOX + PaddleOCR)

Sampai model ini ada, edge memakai detektor teks PaddleOCR generik + recognizer PaddleOCR PP-OCRv6 small
(`make models`). Itu cukup untuk demo, tapi rawan membaca teks lain di frame (stiker,
spanduk). Detektor plat khusus + recognizer yang di-fine-tune pada plat Indonesia membuatnya akurat.

Lisensi: YOLOX dan PaddleOCR Apache-2.0. **Jangan** pakai `ultralytics` (AGPL) untuk model produksi
(CLAUDE.md hard rule 1).

## 1. Kumpulkan data di lokasi gate

```bash
uv run --project edge python tools/anpr/collect.py rtsp://user:pass@10.10.1.11/stream1 --every 2 --frames
```

- Ambil siang, malam (IR), hujan, silau; plat putih (baru) dan hitam (lama). Target ≥ 1.000 frame dan
  ≥ 2.000 crop dari ≥ 300 kendaraan berbeda.
- `--frames` menyimpan frame utuh untuk melatih detektor. Frame bisa memuat wajah (data pribadi):
  simpan di mesin proyek, jangan di repo, hapus setelah training.

## 2. Detektor plat (YOLOX-s, 1 kelas `plate`)

1. Beri label kotak plat di `frames/` (Label Studio atau CVAT, ekspor format COCO). Kotak cukup baris
   nomornya (`D 8783 FW`), tanpa baris masa berlaku: recognizer membaca satu baris teks.
2. Clone https://github.com/Megvii-BaseDetection/YOLOX, buat exp `exps/plate_s.py` dari `yolox_s.py`
   dengan `num_classes = 1`, `input_size = test_size = (640, 640)`, path dataset COCO di atas.
3. Train dari bobot COCO `yolox_s.pth`:
   `python tools/train.py -f exps/plate_s.py -d 1 -b 16 --fp16 -o -c yolox_s.pth`
4. Export **tanpa** `--decode_in_inference` (edge mendekode grid sendiri):
   `python tools/export_onnx.py -f exps/plate_s.py -c YOLOX_outputs/plate_s/best_ckpt.pth --output-name plate_det.onnx`
5. Salin ke `edge/models/plate_det.onnx`. Edge otomatis memakai YOLOX bila file ini ada
   (`anpr.detector.model`), ambang `anpr.detector.conf`.

## 3. Recognizer plat (fine-tune PaddleOCR PP-OCRv6 small)

1. Koreksi kolom `plate` di `labels.csv`, lalu buat `rec_gt_train.txt` / `rec_gt_val.txt` berformat
   `crops/xxx.jpg<TAB>B 9123 KXA` (pisah 90/10 per kendaraan, bukan per crop).
2. Pakai dict bawaan v6 (`ppocr/utils/dict/ppocrv6_dict.txt`) dan bobot `PP-OCRv6_small_rec_pretrained`.
   Dict khusus `0`-`9` `A`-`Z` + data sintetis satu font sudah dicoba: 97% di sintetis, 10% di plat asli
   (model menghafal bentuk huruf fontnya).
3. Di repo PaddleOCR, salin `configs/rec/PP-OCRv6/PP-OCRv6_small_rec.yml`, set `use_space_char: true`,
   path data di atas, `pretrained_model` = bobot di atas, dan setel ringan (lr ~5e-5, beberapa epoch).
   Train: `python tools/train.py -c plate_rec.yml`.
4. Export: `python tools/export_model.py -c plate_rec.yml -o Global.pretrained_model=output/best_accuracy`
   lalu `paddle2onnx --model_dir inference/ --model_filename inference.json --params_filename inference.pdiparams --save_file model.onnx`.
5. Ganti isi `edge/models/plate_rec/` dengan `model.onnx` + `inference.yml` hasil export (recognizer
   membaca karakter dari metadata model, lalu `dict.txt`, lalu `inference.yml`).

## 4. Ukur sebelum dipasang

Jalankan pipeline (`read_plate`) pada set validasi yang tidak ikut training dan hitung akurasi plat
utuh (semua karakter benar). Ganti model di site hanya bila lebih baik dari model yang terpasang.
