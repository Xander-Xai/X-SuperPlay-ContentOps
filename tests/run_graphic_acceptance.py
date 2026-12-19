"""Export viewable seven-platform synthetic offline samples. Never deliver."""
from __future__ import annotations

import argparse
import hashlib
import html
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import test_shared_copy as six
import test_x_post as x


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new directory for synthetic output")
    out = parser.parse_args().out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    results = []
    with TemporaryDirectory() as tmp:
        case = six.SharedCopyTests()
        try:
            case.setUp()
            case.package()
            platforms = ["wechat_article", "zhihu", "csdn", "juejin", "toutiao", "weibo"]
            batch = six.graphic_offline.build(case.root, case.graphic, platforms)
            verified = six.graphic_offline.verify(case.root, case.graphic, batch["batch"], platforms)
            for item in verified["platforms"]:
                pid = item["platform"]
                draft = json.loads((case.graphic / item["draft_ref"].removeprefix("project://")).read_bytes())
                body = draft["body"]
                suffix = {"html": "html", "markdown": "md", "text": "txt"}[item["native_format"]]
                name = f"{pid}.{suffix}"
                if suffix == "html":
                    body = '<!doctype html><meta charset="utf-8"><title>Offline fixture</title>' + body
                (out / name).write_text(body, encoding="utf-8")
                results.append({"platform": pid, "artifact": name, "state": "OFFLINE_PROJECTION",
                                "scope": item["native_format"], "adapter_draft_sha256": item["draft_file_sha256"],
                                "offline_batch": batch["batch"], "native_editor": "NOT_RUN"})
        finally:
            case.doCleanups()

        project = x._project(tmp)
        sample = x._post()
        cid = sample["content_id"]
        (project / "posts" / f"{cid}.json").write_text(json.dumps(sample), encoding="utf-8")
        run = x._run([str(project), "--package", "--id", cid, "--json"])
        payload = json.loads(run.stdout)
        if run.returncode:
            raise RuntimeError(f"X manual package blocked: {payload.get('issues', payload.get('error'))}")
        (out / "x.txt").write_text("\n\n".join([part["text"] for part in payload["package"]["copy"]["parts"]]), encoding="utf-8")
        results.append({"platform": "x", "artifact": "x.txt", "state": "OFFLINE_MANUAL_PACKAGE",
                        "scope": "short post; not X Articles or shared-copy reuse", "native_editor": "NOT_RUN"})

    for row in results:
        row.update({"sha256": hashlib.sha256((out / row["artifact"]).read_bytes()).hexdigest(),
                    "owner_review": "NOT_RUN", "actual_delivery": "NOT_RUN",
                    "production_ready": False, "published": False, "synthetic": True})
    (out / "matrix.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    sections = []
    for row in results:
        body = (out / row["artifact"]).read_text(encoding="utf-8")
        sections.append(f'<section><h2>{row["platform"]}</h2><a href="{row["artifact"]}">原始本地样本</a>'
                        f'<pre>{html.escape(body)}</pre></section>')
    (out / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        '<title>ContentOps 离线样本</title><style>body{max-width:42rem;margin:2rem auto;padding:1rem;'
        'font:16px/1.6 system-ui}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style>'
        '<h1>七平台离线投影样本</h1><p>合成测试，非本人作品。均未经原生编辑器、上传或发布验收。</p>'
        + "".join(sections), encoding="utf-8")


if __name__ == "__main__":
    main()
