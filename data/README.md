# data/

Fingerspelling training data lives here. It is **not** part of the repository: the hand recordings
weigh hundreds of megabytes and contain personal video, and the CSV windows are easy to regenerate.

```
data/
  datasets/   CSV windows of 6 frames: 21 hand points + class label (what the model learns from)
  records/    video (*.avi), per-frame points (*.pkl) and labels (*.json) of every recording
  samples/    short demo clips to check the pipeline (--video)
```

How to get your own data:

```bash
python tools/dataset_manager.py            # record and label: S saves a CSV into data/datasets/
python training/analyze_dataset.py         # class distribution
python training/train_fingerspelling.py    # CV report and model export into handpilot/assets/models/
```

How to measure quality honestly (leave-one-recording-out): see
[docs/ARCHITECTURE.md](../docs/ARCHITECTURE.md#fingerspelling).

---

**По-русски.** Здесь лежат данные для обучения дактиля; в репозиторий они не входят (видео рук весит
сотни мегабайт и содержит личное видео). Структура и команды — выше; подробности в
[docs/ARCHITECTURE.ru.md](../docs/ARCHITECTURE.ru.md#дактиль).
