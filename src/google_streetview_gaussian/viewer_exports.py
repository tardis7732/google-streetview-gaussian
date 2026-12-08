"""Export preserved Street View pixels from the local viewer, without synthesis."""
from datetime import datetime, timezone
from pathlib import Path
import math
import shutil
import uuid

from PIL import Image

from .cubemap import linear_to_srgb
from .io import read, write
from .panorama import cube_from_image, project


def settings(body):
    if not isinstance(body, dict):
        raise ValueError('이미지 추출 설정이 올바르지 않습니다.')
    mode = body.get('mode')
    if mode not in {'cube', 'panorama'}:
        raise ValueError('큐브 또는 파노라마를 선택하세요.')
    size = body.get('cube_size', 1280)
    if type(size) is not int or size not in {1024, 1280, 2048}:
        raise ValueError('큐브 크기는 1024, 1280, 2048px 중 선택하세요.')
    result = dict(mode=mode, cube_size=size)
    if mode == 'panorama':
        width = body.get('width', 3840)
        if type(width) is not int or width not in {1920, 2560, 3840}:
            raise ValueError('파노라마 너비를 다시 선택하세요.')
        values = {}
        for key, default in [('aspect', 2.5), ('hfov', 225), ('bottom', 30), ('yaw', 180)]:
            value = body.get(key, default)
            if type(value) not in {int, float} or not math.isfinite(value):
                raise ValueError('각도와 비율은 유효한 숫자여야 합니다.')
            values[key] = float(value)
        if values['aspect'] not in {2., 2.5, 3.} or values['hfov'] not in {180., 225., 270.} or values['bottom'] not in {10., 20., 30.}:
            raise ValueError('지원하는 파노라마 비율·화각·아래쪽 범위를 선택하세요.')
        result.update(width=width, **values)
        result['yaw'] %= 360
    return result


def export_reference(root, downloads, body):
    options = settings(body)
    root, downloads = Path(root).resolve(), Path(downloads).resolve()
    index, metadata = read(root / 'panorama_index.json'), read(root / 'manifest.json')
    source = next((s for s in index['sources'] if s['id'] == body.get('source_id')), None)
    if source is None or str(source.get('date', ''))[:7] != metadata.get('date'):
        raise ValueError('선택한 촬영월의 원본을 찾지 못했습니다.')
    image = (root / source['file']).resolve()
    if not image.is_relative_to(root) or not image.is_file():
        raise ValueError('데이터 폴더 안의 원본 파노라마가 필요합니다.')
    # A separate folder avoids browser multi-download prompts and overwrites.
    stem = 'streetview_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '_' + options['mode'] + '_' + uuid.uuid4().hex[:10]
    downloads.mkdir(parents=True, exist_ok=True)
    folder = downloads / stem
    folder.mkdir()
    try:
        if options['mode'] == 'cube':
            sampler, info = cube_from_image(image, options['cube_size'])
            frames = []
            for camera, linear in zip(sampler.cameras, sampler.linear):
                file = folder / (camera['face'] + '.png')
                Image.fromarray(linear_to_srgb(linear)).save(file)
                frames.append(dict(camera, pano_id=source['id'], file_path=file.name))
            write(folder / 'manifest.json', dict(
                frames=frames, source_id=source['id'], date=source['date'],
                source_sha256=info['source_sha256'], cube_size=options['cube_size'],
                coordinate_frame='panorama CV: +X right, +Y down, +Z forward',
                generative_ai_used=False, inpainting_used=False))
        else:
            project(folder / 'panorama.png', image=image, **{k: v for k, v in options.items() if k != 'mode'})
            info = read(folder / 'panorama.json')
            info.pop('source', None)  # Keep machine-specific input paths out of shared metadata.
            write(folder / 'panorama.json', dict(info, source_id=source['id'], date=source['date']))
        return dict(folder=str(folder), mode=options['mode'], source_id=source['id'],
                    files=sorted(folder.iterdir()))
    except Exception:
        # Only remove the unique export folder created by this call.
        shutil.rmtree(folder)
        raise
