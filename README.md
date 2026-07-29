# ollama-template-check

A dependency-free preflight for Ollama evaluation runs.

A user ran 288 prompts through an imported Qwen3 GGUF and saw no thinking, then rendered 20 prompts outside Ollama with the same weights and saw deliberation every time. In [`POST /api/show`](https://docs.ollama.com/api-reference/show-model-details), three imports preserved different `TEMPLATE` instructions inside their `modelfile` fields while exposing the same 4,168-character active `template`. [Their report](https://www.reddit.com/r/ollama/comments/1v9xewn/check_apishow_before_trusting_template_on_an/) is the failure this tool checks before a long batch begins.

`ollama-template-check` extracts the saved Modelfile `TEMPLATE`, compares it byte-for-byte with `/api/show`'s active `template` field, prints SHA-256 fingerprints for both, and exits nonzero on drift. It never loads the model or runs inference.

## Install

Python 3.9 or newer is required. There are no runtime dependencies.

```sh
python -m pip install .
```

## Use against Ollama

```console
$ ollama-template-check my-qwen3:latest
OK my-qwen3:latest saved=sha256:3d9... active=sha256:3d9...
$ echo $?
0
```

The default endpoint is `http://127.0.0.1:11434/api/show`. Set `OLLAMA_HOST` or pass `--host` for another local server:

```sh
ollama-template-check my-qwen3 --host http://ollama.internal:11434
```

A mismatch exits 1 and prints two different full fingerprints:

```console
$ ollama-template-check my-qwen3
DRIFT my-qwen3 saved=sha256:... active=sha256:...
$ echo $?
1
```

Input, network, and malformed-Modelfile errors exit 2. Templates are not printed because they can be large or contain private system text.

## Reproduce with the fixtures

Check a captured `/api/show` response without a running Ollama server:

```console
$ ollama-template-check demo --response fixtures/mismatching-show.json
DRIFT demo saved=sha256:... active=sha256:...
$ echo $?
1

$ ollama-template-check demo --response fixtures/matching-show.json
OK demo saved=sha256:... active=sha256:...
```

Use `--response -` to read JSON from standard input.

## Test

```sh
python -m unittest discover -s tests -v
```

The test suite covers multiline Modelfile parsing, matching and drifting fixtures, malformed responses, and a real local HTTP round trip to `/api/show`.

## Scope

This detects disagreement between the serialized `TEMPLATE` in the `modelfile` field and the separate `template` field Ollama documents as the template used to render prompts. It does not inspect a GGUF's embedded Jinja template, prove which bytes reached a model runner, or diagnose other causes of changed thinking behavior.

## License

MIT
