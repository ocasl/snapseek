from __future__ import annotations
import ctypes, gc, logging, sys, threading
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from PIL import Image
from . import config
from .image_support import register_image_formats
from .utils import resource_path; LOGGER = logging.getLogger("snapseek.embedding"); register_image_formats()
@dataclass
class EmbeddingConfig:
    openclip_model: "str" = config.OPENCLIP_MODEL
    openclip_pretrained: "str" = config.OPENCLIP_PRETRAINED
    device: "str" = config.DEVICE

class EmbeddingService:
    """OpenCLIP image encoder for local image-to-image search."""
    def __init__(self, options: "EmbeddingConfig | None"=None):
        if not options:
            options
        self.options = EmbeddingConfig(); self._lock = threading.RLock(); self._loaded = False; self._device = None; self._model = None; self._preprocess = None
    
    @property
    def model_key(self) -> "str":
        return f"openclip:{self.options.openclip_model}:{self.options.openclip_pretrained}"
    
    @property
    def is_loaded(self) -> "bool":
        with self._lock:
            pass
        None(None, None)
        return self._loaded
    
    @property
    def device_name(self) -> "str":
        with self._lock:
            pass
        None(None, None)
        return ""
    
    def _select_device(self):
        import torch
        if self.options.device and self.options.device != "auto":
            return torch.device(self.options.device)
        elif torch.cuda.is_available():
            return torch.device("cuda")
        
        return torch.device("cpu")
    
    def load(self) -> "None":
        try:
            with self._lock:
                pass
            if self._loaded:
                return None
            import open_clip, torch
            selected_device = self._select_device()
            pretrained = self._resolve_pretrained(open_clip)
            model, preprocess = self._create_model(open_clip, selected_device, pretrained)
            while 1:
                model.eval()
                self._device = selected_device
                self._model = model
                self._preprocess = preprocess
                self._loaded = True
                None(None, None)
                torch.cuda.empty_cache()
        except Exception:
            pass
        selected_device = torch.device("cpu"); model, preprocess = self._create_model(open_clip, selected_device, pretrained)
    
    def _resolve_pretrained(self, open_clip) -> "str":
        bundled_visual = resource_path("models/open_clip_visual.safetensors")
        if bundled_visual.is_file():
            LOGGER.info("Using bundled visual-only OpenCLIP weights: %s", bundled_visual)
            return str(bundled_visual)
        bundled = resource_path("models/open_clip_model.safetensors")
        if bundled.is_file():
            LOGGER.info("Using bundled OpenCLIP weights: %s", bundled)
            return str(bundled)
        pretrained = self.options.openclip_pretrained
        if Path(pretrained).is_file():
            return pretrained
        try:
            if not open_clip.get_pretrained_cfg(self.options.openclip_model, pretrained):
                open_clip.get_pretrained_cfg(self.options.openclip_model, pretrained)
            cfg = {}
            repo_id = str(cfg.get("hf_hub") or "").rstrip("/")
            if not repo_id:
                return pretrained
            from huggingface_hub import try_to_load_from_cache
            for filename in ("open_clip_model.safetensors", "open_clip_pytorch_model.bin", "pytorch_model.bin"):
                cached = try_to_load_from_cache(repo_id, filename)
                if not isinstance(cached, str):
                    continue
                elif not Path(cached).is_file():
                    pass
                LOGGER.info("Using cached OpenCLIP weights: %s", cached)
            return cached
            return pretrained
        except:
            pass
    
    def _create_model(self, open_clip, device, pretrained: "str"):
        if Path(pretrained).suffix.lower() == ".safetensors":
            try:
                return self._create_visual_model(open_clip, device, Path(pretrained))
                while 1:
                    full_model, _, preprocess = open_clip.create_model_and_transforms(self.options.openclip_model, pretrained=pretrained, device=device)
                    visual_model = full_model.visual
                    del full_model
                    gc.collect()
                    return (visual_model, preprocess)
            except:
                pass
    
    def _create_visual_model(self, open_clip, device, checkpoint_path: "Path"):
        from open_clip.model import CLIPVisionCfg, _build_vision_tower
        from safetensors import safe_open
        model_cfg = open_clip.get_model_config(self.options.openclip_model)
        if not model_cfg or "embed_dim" not in model_cfg or "vision_cfg" not in model_cfg:
            raise RuntimeError(f"OpenCLIP model config not found: {self.options.openclip_model}")
        visual_model = _build_vision_tower(int(model_cfg["embed_dim"]), CLIPVisionCfg(**model_cfg["vision_cfg"]))
        with safe_open(checkpoint_path, framework="pt", device="cpu") as checkpoint:
            keys = list(checkpoint.keys())
            prefixed = any(key.startswith("visual.") for key in keys)
            state_dict = {
                (key.removeprefix("visual.") if prefixed else key): checkpoint.get_tensor(key)
                for key in keys
                if (not prefixed or key.startswith("visual."))
            }
        visual_model.load_state_dict(state_dict, strict=True)
        del state_dict
        visual_model.to(device=device)
        pretrained_cfg = open_clip.get_pretrained_cfg(self.options.openclip_model, self.options.openclip_pretrained) or {}
        preprocess = open_clip.image_transform(
            image_size=visual_model.image_size,
            is_train=False,
            mean=pretrained_cfg.get("mean"),
            std=pretrained_cfg.get("std"),
            interpolation=pretrained_cfg.get("interpolation"),
            resize_mode=pretrained_cfg.get("resize_mode"),
        )
        gc.collect()
        LOGGER.info("Loaded visual-only OpenCLIP encoder; text tower was skipped")
        return visual_model, preprocess
    
    def encode_image(self, image_path: "Path | str") -> "np.ndarray":
        self.load()
        with self._lock:
            pass
        None(None, None)
        return self._encode_image(image_path)
    
    def _encode_image(self, image_path: "Path | str") -> "np.ndarray":
        import torch
        with Image.open(image_path) as image:
            image = image.convert("RGB")
            tensor = self._preprocess(image).unsqueeze(0)
            input_dtype = self._model.conv1.weight.dtype
            tensor = tensor.to(device=self._device, dtype=input_dtype)
        
        with torch.inference_mode():
            features = self._model(tensor)
            features = features / features.norm(dim=-1, keepdim=True)
        return features.detach().cpu().numpy().astype(np.float32)[0]
    
    def unload(self) -> "bool":
        with self._lock:
            pass
        if not self._loaded:
            return False
        model = self._model; self._model = None; self._preprocess = None; self._device = None; self._loaded = False; None(None, None)
        del model
        try:
            import torch
            if torch.cuda.is_available():
                torch.cuda.empty_cache()
                while 1:
                    gc.collect()
                    self._trim_working_set()
                    LOGGER.info("AI image encoder unloaded to reduce idle memory")
        except Exception:
            pass
    
    @staticmethod
    def _trim_working_set() -> "None":
        if sys.platform != "win32":
            return None
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.GetCurrentProcess.restype = ctypes.c_void_p
            kernel32.SetProcessWorkingSetSize.argtypes = [ctypes.c_void_p,
                ctypes.c_size_t,
                ctypes.c_size_t]
            kernel32.SetProcessWorkingSetSize.restype = ctypes.c_int
            kernel32.SetProcessWorkingSetSize(kernel32.GetCurrentProcess(), ctypes.c_size_t(-1), ctypes.c_size_t(-1))
        except (AttributeError,
            
            OSError, TypeError, ValueError, ctypes.ArgumentError):
            pass
