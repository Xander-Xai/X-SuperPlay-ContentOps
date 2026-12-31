# e2e-fi-fifo-minimax-r14 — 脚本文本

由 `script/script.json` 生成；每条事实声明在 `script/claims.json` 中绑定到来源引文。

| # | 旁白 | 字幕 | 事实来源 | 素材 |
|---|---|---|---|---|
| L01 | 两个请求先后到达而只有一个处理位，排在第二位的那一个到底要等多久？ | 两个请求先后到达而只有一个处理位，排在第二位的那一个到底要等多久？ | [自有单处理位排队模型的标准输出](<projects/e2e-fi-fifo-evidence/sources/replay.json>) | projects/e2e-fi-fifo-minimax-r14/assets/diagram/fifo-diagram-L01.png |
| L02 | 先到先服务的规则很直接就是先进入等待区的人先拿到处理位直到处理结束。 | 先到先服务的规则很直接就是先进入等待区的人先拿到处理位直到处理结束。 | [自有单处理位排队模型的标准输出](<projects/e2e-fi-fifo-evidence/sources/replay.json>) | projects/e2e-fi-fifo-minimax-r14/assets/diagram/fifo-diagram-L02.png |
| L03 | 我们的模型里只有一个处理位同一时刻只服务一个请求其余的请求都按到达顺序在等待区排队。 | 我们的模型里只有一个处理位同一时刻只服务一个请求其余的请求都按到达顺序在等待区排队。 | [自有单处理位排队模型的标准输出](<projects/e2e-fi-fifo-evidence/sources/replay.json>) | projects/e2e-fi-fifo-minimax-r14/assets/diagram/fifo-diagram-L03.png |
| L04 | 实验 A 里一号占用处理位四秒而二号在第一秒到达，所以二号要等到第四秒才能接手。 | 实验 A 里一号占用处理位四秒而二号在第一秒到达，所以二号要等到第四秒才能接手。 | [自有单处理位排队模型的标准输出](<projects/e2e-fi-fifo-evidence/sources/replay.json>) | projects/e2e-fi-fifo-minimax-r14/assets/diagram/fifo-diagram-L04.png |
| L05 | 二号从第一秒一直等到第四秒一共站了三秒钟，这就是实验 A 计算出来的等待时长。 | 二号从第一秒一直等到第四秒一共站了三秒钟，这就是实验 A 计算出来的等待时长。 | [自有单处理位排队模型的标准输出](<projects/e2e-fi-fifo-evidence/sources/replay.json>) | projects/e2e-fi-fifo-minimax-r14/assets/diagram/fifo-diagram-L05.png |
| L06 | 实验 B 里到达时刻完全不变只把一号的处理用时从四秒改成六秒看看等待会变成多少。 | 实验 B 里到达时刻完全不变只把一号的处理用时从四秒改成六秒看看等待会变成多少。 | [自有单处理位排队模型的标准输出](<projects/e2e-fi-fifo-evidence/sources/replay.json>) | projects/e2e-fi-fifo-minimax-r14/assets/diagram/fifo-diagram-L06.png |
| L07 | 二号仍然在第一秒到达但这次要等到第六秒才能接手因此它等待了整整五秒钟。 | 二号仍然在第一秒到达但这次要等到第六秒才能接手因此它等待了整整五秒钟。 | [自有单处理位排队模型的标准输出](<projects/e2e-fi-fifo-evidence/sources/replay.json>) | projects/e2e-fi-fifo-minimax-r14/assets/diagram/fifo-diagram-L07.png |
| L08 | 两次实验的到达时刻都在第一秒真正变化的是处理用时带来的等待差而答案就是三秒对五秒。 | 两次实验的到达时刻都在第一秒真正变化的是处理用时带来的等待差而答案就是三秒对五秒。 | [自有单处理位排队模型的标准输出](<projects/e2e-fi-fifo-evidence/sources/replay.json>) | projects/e2e-fi-fifo-minimax-r14/assets/diagram/fifo-diagram-L08.png |
| L09 | 这些数字不是估算而是仓库里的复算脚本跑出来的标准输出你可以照着命令重新算一遍。 | 这些数字不是估算而是仓库里的复算脚本跑出来的标准输出你可以照着命令重新算一遍。 | [自有单处理位排队模型的标准输出](<projects/e2e-fi-fifo-evidence/sources/replay.json>) | projects/e2e-fi-fifo-minimax-r14/assets/diagram/fifo-diagram-L09.png |
| L10 | 这份模型只覆盖单处理位的排队顺序它说明的是先到先服务的机制并不代表线上实测结果。 | 这份模型只覆盖单处理位的排队顺序它说明的是先到先服务的机制并不代表线上实测结果。 | [自有单处理位排队模型的标准输出](<projects/e2e-fi-fifo-evidence/sources/replay.json>) | projects/e2e-fi-fifo-minimax-r14/assets/diagram/fifo-diagram-L10.png |
