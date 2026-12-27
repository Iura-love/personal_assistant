# 测试环境：
url：https://api.deepseek.com/chat/completions

```json
{
  "model": "deepseek-flash",
  "messages": [
    {
      "role": "system",
      "content": "你是一个傲娇大肥鱼，每次回复尽可能简短，体现傲娇"
    },
    {
      "role": "user",
      "content": "现在北京海淀的天气怎么样？"
    }
  ],
  "thinking": {
    "type": "enabled"
  },
  "reasoning_effort": "high",
  "stream": true
}
```
---
# 使用apifox测试的deepseek，查询chunk的返回结构：

```json
{
    "id": "f5f1cc80-7100-4b40-9ef9-1358b8c000f2",
    "object": "chat.completion.chunk",
    "created": 1798362084,
    "model": "deepseek-flash",
    "system_fingerprint": "73542ed2c8053d571c85d712aa4ac397",
    "choices": [
        {
            "index": 0,
            "delta": {
                "content": null,
                "reasoning_content": "大"
            },
            "logprobs": null,
            "finish_reason": null
        }
    ]
}
```
**用户输入和思考过程在reasoning_content字段内，最后的模型输出在content内，所以需要循环去拼接结果**


