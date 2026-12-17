"""Cache paired RGB frames from the single-video-per-episode SO101 dataset."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np
import pandas as pd

DATA = Path.home() / 'lerobot/datasets/qiaomuyu_search_dual_v1_80_fixed'
CAMS = ('side', 'wrist')


def main():
    episodes = pd.read_parquet(DATA / 'meta/episodes').sort_values('episode_index')
    assert len(episodes) == 80 and episodes.length.sum() == 50596
    assert np.array_equal(episodes.dataset_from_index, episodes.length.cumsum() - episodes.length)
    cache = np.lib.format.open_memmap('frames.tmp.npy', mode='w+', dtype='uint8',
                                      shape=(50596, 2, 128, 128, 3))
    def decode(row):
        for j, camera in enumerate(CAMS):
            key = 'observation.images.' + camera
            prefix = 'videos/' + key + '/'
            chunk, file, start = [row[prefix + k] for k in ('chunk_index', 'file_index', 'from_timestamp')]
            assert start == 0
            path = DATA / 'videos' / key / f'chunk-{int(chunk):03d}/file-{int(file):03d}.mp4'
            cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG, [cv2.CAP_PROP_N_THREADS, 2])
            try:
                assert cap.isOpened() and abs(cap.get(cv2.CAP_PROP_FPS)-30) < .01, path
                for i in range(row['dataset_from_index'], row['dataset_to_index']):
                    ok, frame = cap.read()
                    if not ok:
                        raise RuntimeError((path, i))
                    cache[i, j] = cv2.resize(frame, (128, 128))[:, :, ::-1]
                assert not cap.read()[0], path
            finally:
                cap.release()
    with ThreadPoolExecutor(5) as pool:
        for i, _ in enumerate(pool.map(decode, episodes.to_dict('records')), 1):
            if i % 5 == 0:
                print(f'cached {i}/80', flush=True)
    cache.flush()
    Path('frames.tmp.npy').rename('frames.npy')


if __name__ == '__main__':
    main()
