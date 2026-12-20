# Watermark Studio — Universal

A local Tkinter watermark editor for photos and PDFs.

Install: `python3 -m pip install -r requirements.txt` then `python3 main.py`.

Upload a photo or PDF. Choose text or logo, font, colour, size, opacity and rotation. Drag the watermark on the preview or enter centre X/Y (pixels for photos, points for PDFs; origin top left). Presets reset custom placement. Rotation is clockwise around the centre. PDF all-pages mode uses relative placement across differently sized pages. Turn it off to edit each page independently; new pages start without a watermark, and the Watermark ON/OFF button enables it. Turning all-pages mode back on uses the current page's settings. Export saves a new PDF with transparent raster watermark overlays, retaining original page content. Encrypted PDFs are not supported. Settings are session-only. PyMuPDF is AGPL/commercial licensed; review its licensing before distributing a proprietary product.

**Release status:** Source upload is incomplete; standalone desktop downloads are not yet available.
