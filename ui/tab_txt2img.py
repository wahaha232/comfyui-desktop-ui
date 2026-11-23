from ui.generate_tab import GenerateTab


class Txt2ImgTab(GenerateTab):
    workflow_name = "txt2img"
    tab_key = "txt2img"
    default_preset = "512×768"
    auto_upscale_supported = True
    supports_styles = True
