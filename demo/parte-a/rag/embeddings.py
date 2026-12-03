"""Embeddings com o multilingual-e5-small em ONNX (int8), na CPU, sem PyTorch e sem API paga.

Adaptado do Assistente do regulamento da UFG (github.com/hugo-guigo/rag-ufg). O E5 espera os prefixos
"query: " na pergunta e "passage: " no documento. O vetor é a média dos tokens, normalizada para norma 1:
assim, distância de cosseno e produto interno dão a mesma ordem.
"""
import os

import numpy as np

os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

REPOSITORIO = "Xenova/multilingual-e5-small"
REVISAO = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"  # versão fixa do modelo
DIMENSAO = 384


class Embedder:
    def __init__(self):
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        modelo = hf_hub_download(REPOSITORIO, "onnx/model_quantized.onnx", revision=REVISAO)
        tokenizador = hf_hub_download(REPOSITORIO, "tokenizer.json", revision=REVISAO)
        self.tokenizador = Tokenizer.from_file(tokenizador)
        self.tokenizador.enable_truncation(512)
        self.tokenizador.enable_padding(pad_id=self.tokenizador.token_to_id("<pad>"), pad_token="<pad>")
        self.sessao = ort.InferenceSession(modelo, providers=["CPUExecutionProvider"])
        self.entradas = {e.name for e in self.sessao.get_inputs()}

    def _codificar(self, textos: list[str]) -> np.ndarray:
        cod = self.tokenizador.encode_batch(textos)
        ids = np.array([c.ids for c in cod], dtype=np.int64)
        mascara = np.array([c.attention_mask for c in cod], dtype=np.int64)
        feed = {"input_ids": ids, "attention_mask": mascara}
        if "token_type_ids" in self.entradas:
            feed["token_type_ids"] = np.zeros_like(ids)
        estados = self.sessao.run(None, feed)[0]
        m = mascara[..., None].astype(np.float32)
        media = (estados * m).sum(axis=1) / np.clip(m.sum(axis=1), 1e-9, None)
        return (media / np.linalg.norm(media, axis=1, keepdims=True)).astype(np.float32)

    def documentos(self, textos: list[str], lote: int = 16) -> np.ndarray:
        return np.vstack([self._codificar([f"passage: {t}" for t in textos[i:i + lote]])
                          for i in range(0, len(textos), lote)])

    def pergunta(self, texto: str) -> np.ndarray:
        return self._codificar([f"query: {texto}"])[0]
