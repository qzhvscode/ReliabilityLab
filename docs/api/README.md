# 接口契约

`openapi.yaml` 由 FastAPI 应用生成，是前后端之间的唯一契约：

```powershell
python -m reliabilitylab_api.openapi_export
```

`api/tests/test_api.py` 会断言提交的文件与代码生成的 schema 完全一致。修改契约需重新生成文件并随 PR 审查；Gemini 据此生成 TypeScript 类型。
