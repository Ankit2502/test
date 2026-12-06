from __future__ import annotations
import io, os, zipfile
from typing import Iterable
import fitz
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from PIL import Image
from pypdf import PdfReader, PdfWriter

app = FastAPI(title="Paperflow PDF Toolkit API", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173","http://127.0.0.1:5173"], allow_methods=["*"], allow_headers=["*"])
MAX_MB = int(os.getenv("MAX_UPLOAD_MB","100"))
MAX_BYTES = MAX_MB * 1024 * 1024

def read_pdf(data: bytes) -> PdfReader:
    if not data: raise HTTPException(400,"The uploaded file is empty.")
    if len(data)>MAX_BYTES: raise HTTPException(413,f"File exceeds {MAX_MB} MB.")
    try:
        reader=PdfReader(io.BytesIO(data),strict=False)
        if reader.is_encrypted: raise HTTPException(400,"Password-protected PDFs are not supported.")
        if not reader.pages: raise HTTPException(400,"The PDF has no pages.")
        return reader
    except HTTPException: raise
    except Exception as exc: raise HTTPException(400,"Could not read this PDF. Check that it is valid.") from exc

async def read_upload(upload: UploadFile) -> bytes:
    data=await upload.read()
    if len(data)>MAX_BYTES: raise HTTPException(413,f"File exceeds {MAX_MB} MB.")
    return data

def parse_pages(expression: str,total: int) -> list[int]:
    if not expression.strip(): raise HTTPException(400,"Enter at least one page number or range.")
    result=[]
    try:
        for part in expression.split(","):
            part=part.strip()
            if not part: continue
            if "-" in part:
                a,b=map(int,part.split("-",1))
                if a>b: raise ValueError()
                result.extend(range(a-1,b))
            else: result.append(int(part)-1)
    except ValueError as exc: raise HTTPException(400,"Use page numbers such as 1,3,5-7.") from exc
    if not result or any(p<0 or p>=total for p in result): raise HTTPException(400,f"Pages must be between 1 and {total}.")
    if len(set(result))!=len(result): raise HTTPException(400,"Do not repeat page numbers.")
    return result

def write_pages(reader: PdfReader,indexes: Iterable[int]) -> bytes:
    writer=PdfWriter()
    for i in indexes: writer.add_page(reader.pages[i])
    out=io.BytesIO(); writer.write(out); return out.getvalue()

def pdf_response(data: bytes,name="processed.pdf"):
    return StreamingResponse(io.BytesIO(data),media_type="application/pdf",headers={"Content-Disposition":f'attachment; filename="{name}"'})

def zip_response(data: io.BytesIO,name="output.zip"):
    data.seek(0); return StreamingResponse(data,media_type="application/zip",headers={"Content-Disposition":f'attachment; filename="{name}"'})

@app.get("/api/health")
def health(): return {"status":"ok","service":"Paperflow PDF Toolkit API"}

@app.post("/api/merge")
async def merge(files: list[UploadFile]=File(...)):
    if len(files)<2: raise HTTPException(400,"Upload at least two PDFs.")
    writer=PdfWriter()
    for f in files:
        for page in read_pdf(await read_upload(f)).pages: writer.add_page(page)
    out=io.BytesIO(); writer.write(out); return pdf_response(out.getvalue(),"merged.pdf")

@app.post("/api/compress")
async def compress(file: UploadFile=File(...),dpi: int=Form(120),quality: int=Form(65)):
    if not 50<=dpi<=300 or not 20<=quality<=95: raise HTTPException(400,"DPI must be 50–300 and quality 20–95.")
    data=await read_upload(file); read_pdf(data); src=fitz.open(stream=data,filetype="pdf"); dst=fitz.open()
    try:
        for page in src:
            pix=page.get_pixmap(matrix=fitz.Matrix(dpi/72,dpi/72),alpha=False)
            img=Image.frombytes("RGB",[pix.width,pix.height],pix.samples); buf=io.BytesIO()
            img.save(buf,format="JPEG",quality=quality,optimize=True); img.close()
            target=dst.new_page(width=page.rect.width,height=page.rect.height); target.insert_image(target.rect,stream=buf.getvalue())
        result=dst.tobytes(deflate=True,garbage=4)
    finally: src.close(); dst.close()
    return pdf_response(result,"compressed.pdf")

@app.post("/api/split")
async def split(file: UploadFile=File(...),ranges: str=Form(...)):
    reader=read_pdf(await read_upload(file)); groups=[x.strip() for x in ranges.split(";") if x.strip()]
    if not groups: raise HTTPException(400,"Separate page groups with semicolons.")
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
        for n,g in enumerate(groups,1): z.writestr(f"split-{n}.pdf",write_pages(reader,parse_pages(g,len(reader.pages))))
    return zip_response(buf,"split-pdfs.zip")

@app.post("/api/extract")
async def extract(file: UploadFile=File(...),pages: str=Form(...)):
    r=read_pdf(await read_upload(file)); return pdf_response(write_pages(r,parse_pages(pages,len(r.pages))),"extracted-pages.pdf")

@app.post("/api/delete")
async def delete(file: UploadFile=File(...),pages: str=Form(...)):
    r=read_pdf(await read_upload(file)); removed=set(parse_pages(pages,len(r.pages))); keep=[i for i in range(len(r.pages)) if i not in removed]
    if not keep: raise HTTPException(400,"You cannot delete every page.")
    return pdf_response(write_pages(r,keep),"pages-deleted.pdf")

@app.post("/api/reorder")
async def reorder(file: UploadFile=File(...),order: str=Form(...)):
    r=read_pdf(await read_upload(file)); indexes=parse_pages(order,len(r.pages))
    if len(indexes)!=len(r.pages) or set(indexes)!=set(range(len(r.pages))): raise HTTPException(400,"Enter every page exactly once in the desired order.")
    return pdf_response(write_pages(r,indexes),"reordered.pdf")

@app.post("/api/rotate")
async def rotate(file: UploadFile=File(...),angle: int=Form(90),pages: str=Form("all")):
    if angle not in (90,180,270): raise HTTPException(400,"Rotation must be 90, 180 or 270.")
    r=read_pdf(await read_upload(file)); chosen=set(range(len(r.pages))) if pages.strip().lower()=="all" else set(parse_pages(pages,len(r.pages)))
    w=PdfWriter()
    for i,p in enumerate(r.pages):
        if i in chosen: p.rotate(angle)
        w.add_page(p)
    out=io.BytesIO(); w.write(out); return pdf_response(out.getvalue(),"rotated.pdf")

@app.post("/api/resize")
async def resize(file: UploadFile=File(...),page_size: str=Form("A4"),width_mm: float=Form(210),height_mm: float=Form(297)):
    r=read_pdf(await read_upload(file)); sizes={"A4":(595.28,841.89),"A3":(841.89,1190.55),"Letter":(612,792)}
    if page_size=="Custom":
        if not (50<=width_mm<=1000 and 50<=height_mm<=1000): raise HTTPException(400,"Custom dimensions must be 50–1000 mm.")
        size=(width_mm*72/25.4,height_mm*72/25.4)
    elif page_size in sizes: size=sizes[page_size]
    else: raise HTTPException(400,"Choose A4, A3, Letter or Custom.")
    w=PdfWriter()
    for p in r.pages: p.scale_to(*size); w.add_page(p)
    out=io.BytesIO(); w.write(out); return pdf_response(out.getvalue(),"resized.pdf")

@app.post("/api/pdf-to-images")
async def pdf_to_images(file: UploadFile=File(...),image_format: str=Form("png"),dpi: int=Form(150)):
    fmt=image_format.lower()
    if fmt not in ("png","jpeg","jpg") or not 72<=dpi<=300: raise HTTPException(400,"Choose PNG/JPEG and DPI 72–300.")
    data=await read_upload(file); read_pdf(data); doc=fitz.open(stream=data,filetype="pdf"); buf=io.BytesIO(); ext="jpg" if fmt in ("jpeg","jpg") else "png"
    try:
        with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED) as z:
            for n,p in enumerate(doc,1):
                pix=p.get_pixmap(matrix=fitz.Matrix(dpi/72,dpi/72),alpha=False); z.writestr(f"page-{n}.{ext}",pix.tobytes(ext))
    finally: doc.close()
    return zip_response(buf,"pdf-images.zip")

@app.post("/api/images-to-pdf")
async def images_to_pdf(files: list[UploadFile]=File(...)):
    if not files: raise HTTPException(400,"Upload at least one image.")
    images=[]
    try:
        for f in files:
            try: images.append(Image.open(io.BytesIO(await read_upload(f))).convert("RGB"))
            except Exception as exc: raise HTTPException(400,f"{f.filename or 'File'} is not a supported image.") from exc
        out=io.BytesIO(); images[0].save(out,format="PDF",save_all=True,append_images=images[1:]); return pdf_response(out.getvalue(),"images-to-pdf.pdf")
    finally:
        for image in images: image.close()
