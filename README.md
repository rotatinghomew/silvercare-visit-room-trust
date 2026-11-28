# 视频探视的来访核身与公私画面隔离

探视预约、护理班次、住户同意和通话交换台的接入资料。项目中的人员、组织、地点、编号和业务记录均为合成资料。

## 运行

使用 Python 3.11，仅依赖标准库。

```sh
python3 -m unittest discover -s tests -v
python3 peer_source.py --port 8765
```

在另一个终端查询本机服务。

```sh
curl --fail http://127.0.0.1:8765/records
```

## 本地来源接口

`GET /health` 查询资料服务是否就绪。`GET /records` 给出资料名。
`GET /records/{catalog}` 返回该类资料的 `records` 数组，`GET /records/{catalog}/{id}` 返回单条资料。
时间标记用带时差的 ISO 8601 字符串。同一份业务对象各次变化用新行表示，由各自资料的事件时间和收悉时间区分。空值表示来源未填写或未知，不代表否定。

## 资料口径

registration 与 visit_bookings 提供来访身份归属和探视邀请。登记主体与房间链接是独立字段。staff_shifts 记录值守时间和床区，room_assignments 将平板与房间、床位分配关联。
resident_choices 描述单人或共同画面同意以及后来取消，各条 received_at 表示接待台收到的时间。shared 画面使用两位住户当时的记录，individual 是各自房间画面。media_facts 是通话台自身观测的接通与停止事实，leg 是通话台分配的媒体支路。

## 合作方回执

`fixtures/operations.json` 给出合作方接收的消息类型与字段。
`POST /partner/{operation}` 还需带调用方的 `message_id`。服务保留收到的消息和对应回执。相同消息编号和内容可重复提交，消息内容不同返回 409。
`GET /partner/{operation}/{message_id}` 查询该合作方是否记录了消息以及它的回执。
部分消息模拟记录后连接异常，`lost_replies` 中的消息在首次提交时返回 503，查询仍能找到真实回执。
合作方回执证明这一方处理了消息，整个业务是否获准由各方各自的数据和承诺决定。此本地服务只在运行期间保留接口接收记录，使用同一合作方进程可连续观察记录。

