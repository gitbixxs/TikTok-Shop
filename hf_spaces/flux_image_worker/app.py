import os

import gradio as gr

MODEL_ID = 'black-forest-labs/FLUX.1-schnell'
MODEL_REVISION = '741f7c3ce8b383c54771c7003378a50191e9efe9'
ENABLED = os.getenv('ENABLE_GENERATION', '0') == '1'
ZERO_GPU = os.getenv('SPACES_ZERO_GPU', '').lower() in ('1', 'true')
SIZES = {
    '9:16_720x1280': (720, 1280),
    '9:16_576x1024': (576, 1024),
    '1:1_1024x1024': (1024, 1024),
}
SAFETY_SUFFIX = (
    ' Photographic, bright natural light, vivid colors, high detail.'
    ' No text, no letters, no watermark, no logo, no real identifiable person,'
    ' no brands, no gore, no nudity.'
)
pipe = None


def health():
    return {
        'service': 'flux-image-worker',
        'version': 'generic-image-v1',
        'generation_enabled': ENABLED,
        'zero_gpu': ZERO_GPU,
        'model_loaded': pipe is not None,
        'model_access_configured': bool(os.getenv('HF_MODEL_TOKEN')),
        'model': MODEL_ID,
        'revision': MODEL_REVISION,
        'license': 'apache-2.0 (FLUX.1-schnell)',
        'capabilities': ['health', 'generic_image'] if pipe is not None else ['health'],
        'sizes': list(SIZES),
    }


def validate_request(prompt, size, seed):
    prompt = str(prompt or '').strip()
    if not 8 <= len(prompt) <= 400:
        raise gr.Error('Prompt must be 8-400 characters.')
    if size not in SIZES:
        raise gr.Error('Unknown size; allowed: ' + ', '.join(SIZES))
    if type(seed) not in (int, float) or not 0 <= seed <= 2147483647 or int(seed) != seed:
        raise gr.Error('Seed must be an integer between 0 and 2147483647')
    return prompt, SIZES[size], int(seed)


if ENABLED:
    if not ZERO_GPU:
        raise RuntimeError('Generation requires ZeroGPU; CPU and dedicated paid GPU modes are blocked')
    if not os.getenv('HF_MODEL_TOKEN'):
        raise RuntimeError('HF_MODEL_TOKEN with accepted model access is required before enabling generation')
    import spaces
    import torch
    from diffusers import FluxPipeline

    pipe = FluxPipeline.from_pretrained(
        MODEL_ID,
        revision=MODEL_REVISION,
        token=os.environ['HF_MODEL_TOKEN'],
        torch_dtype=torch.bfloat16,
    ).to('cuda')

    @spaces.GPU(duration=90)
    def generate_gpu(prompt, width, height, seed):
        with torch.inference_mode():
            image = pipe(
                prompt=prompt + SAFETY_SUFFIX,
                height=height,
                width=width,
                num_inference_steps=4,
                guidance_scale=0.0,
                max_sequence_length=256,
                generator=torch.Generator('cpu').manual_seed(seed),
            ).images[0]
        return image, {
            'model': MODEL_ID,
            'revision': MODEL_REVISION,
            'seed': seed,
            'width': image.width,
            'height': image.height,
            'is_ai_generated': True,
            'license': 'apache-2.0',
            'quality_status': 'pending_review',
        }


def generate_image(prompt, size, seed):
    prompt, (width, height), seed = validate_request(prompt, size, seed)
    if pipe is None:
        raise gr.Error('Generation is disabled. Only the health endpoint is available.')
    try:
        return generate_gpu(prompt, width, height, seed)
    except Exception:
        raise gr.Error('Generation did not complete. Do not retry automatically; inspect quota and Space logs.') from None


def create_app():
    with gr.Blocks() as demo:
        gr.Markdown('# Private FLUX Image Worker\nGeneric 9:16 B-roll images for the Shorts pipeline (FLUX.1-schnell, Apache-2.0).')
        status = gr.JSON(label='Service status')
        gr.Button('Check health').click(health, outputs=status, api_name='health', queue=False)
        prompt = gr.Textbox(label='Prompt', value='macro photograph of a fly on a green leaf')
        size = gr.Dropdown(choices=list(SIZES), value='9:16_720x1280', label='Size')
        seed = gr.Number(value=41, precision=0, label='Seed')
        image = gr.Image(type='pil', label='Unreviewed generated image')
        metadata = gr.JSON(label='Asset metadata')
        gr.Button('Generate image', interactive=ENABLED).click(
            generate_image,
            inputs=[prompt, size, seed],
            outputs=[image, metadata],
            api_name='generate_image',
            concurrency_limit=1,
            concurrency_id='gpu',
        )
    return demo.queue(max_size=2, default_concurrency_limit=1)


if __name__ == '__main__':
    create_app().launch(show_error=False)
