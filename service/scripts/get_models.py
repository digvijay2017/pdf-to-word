"""Downloads the models (about 380 MB) to where Docling looks for them. The one for scans comes with its package."""

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

options = PdfPipelineOptions(ocr_options=RapidOcrOptions(backend="onnxruntime"))
converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})
converter.initialize_pipeline(InputFormat.PDF)
print("The models are ready")
