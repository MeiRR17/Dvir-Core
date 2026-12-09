"""Offline knowledge adapter smoke tests, using synthetic data only."""
import importlib.metadata
from pathlib import Path
from tempfile import TemporaryDirectory
from markitdown import MarkItDown
from qdrant_client import QdrantClient, models

with TemporaryDirectory() as temp:
    path=Path(temp)/"fixture.html"
    path.write_text("<html><body><h1>Dvir fixture</h1><p>Local document.</p></body></html>")
    converted=MarkItDown().convert(str(path)).text_content
    assert "Dvir fixture" in converted and "Local document." in converted
    print("MarkItDown",importlib.metadata.version("markitdown"),"conversion PASS")

client=QdrantClient(":memory:")
try:
    client.create_collection("fixture",vectors_config=models.VectorParams(size=3,distance=models.Distance.COSINE))
    client.upsert("fixture",points=[models.PointStruct(id=1,vector=[1.,0.,0.]),models.PointStruct(id=2,vector=[0.,1.,0.])])
    result=client.query_points("fixture",query=[1.,0.,0.],limit=1).points
    assert len(result)==1 and result[0].id==1
    print("Qdrant client",importlib.metadata.version("qdrant-client"),"embedded vector search PASS")
finally:
    client.close()
