import json
import pytest
import torch
from backend.app import model as m, store


def test_tokenizer_roundtrip_and_unknown():
    words = ["red wheel turns.", "blue sensor waits."]
    t = m.Tokenizer.fit(words)
    assert t.decode(t.encode(words[0])) == words[0]
    assert t.encode("unseen") == [0]
    assert t.vocabulary == m.Tokenizer.fit(reversed(words)).vocabulary


def test_split_and_validation():
    text = (store.ROOT / "model-lab/datasets/robotics.txt").read_text()
    train, val, test = m.split_records(text + "\n" + text, 42)
    assert len(train) == 308 and not (
        set(train) & set(test) or set(val) & set(test) or set(train) & set(val)
    )
    with pytest.raises(ValueError):
        m.split_records("one\none", 42)


def test_causality_shape_gradients():
    torch.manual_seed(5)
    net = m.Decoder(m.Config(context=8, width=16, layers=1), 20)
    a = torch.tensor([[1, 3, 4, 5, 6]])
    b = torch.tensor([[1, 3, 4, 8, 9]])
    logits = net(a)
    assert logits.shape == (1, 5, 20)
    torch.testing.assert_close(logits[:, :3], net(b)[:, :3])
    loss = torch.nn.functional.cross_entropy(logits.flatten(0, 1), b.flatten())
    loss.backward()
    assert net.blocks[0].attention.in_proj_weight.grad.abs().sum() > 0


def test_real_training_checkpoint_reproducible(tmp_path):
    text = store.ROOT / "model-lab/datasets/robotics.txt"
    cfg = m.Config(steps=3, batch=2, width=16, layers=1, context=8)
    stats = m.train(text, tmp_path / "a", cfg)
    again = m.train(text, tmp_path / "b", cfg)
    assert stats["test_loss"] == again["test_loss"] and 0 < stats["perplexity"]
    assert stats["tokens"] == 48 and stats["step"] == 3
    p = tmp_path / "a/checkpoint.pt"
    net, tok = m.load(p)
    torch.manual_seed(cfg.seed)
    initial = m.Decoder(cfg, len(tok.vocabulary))
    assert not torch.equal(initial.output.weight, net.output.weight)
    torch.manual_seed(8)
    sampled = list(m.generate(net, tok, "The ", limit=5))
    assert len(sampled) <= 5
    resumed = m.train(text, tmp_path / "a", cfg, True)
    assert resumed["test_loss"] == stats["test_loss"]
    assert json.loads((tmp_path / "a/tokenizer.json").read_text()) == tok.vocabulary


def test_bundled_checkpoint_metrics_match():
    stats = json.loads((store.STARTER / "metrics.json").read_text())
    net, tok = m.load(store.STARTER / "checkpoint.pt")
    test = m.split_records(
        (store.ROOT / "model-lab/datasets/robotics.txt").read_text(),
        stats["config"]["seed"],
    )[2]
    assert m.evaluate(net, m.sequence(test, tok)) == pytest.approx(
        stats["test_loss"], abs=1e-5
    )
