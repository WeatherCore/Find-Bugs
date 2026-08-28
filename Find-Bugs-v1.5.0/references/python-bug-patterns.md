# Python Bug Patterns

按类目逐项核对。每条模式先看"症状"是否匹配，再看"示例"确认，最后必须做"验证"三查（位置可定位 / 未被后续代码处理 / 未被测试覆盖）才计入报告。

## 1. 可变性与数据共享

### 可变默认参数
- **症状**: 函数多次调用结果互相污染，第二次调用返回了上次的数据
- **根因**: `def f(x=[])` / `def f(x={})`——默认对象在定义时创建一次，跨调用共享
- **示例**:
  ```python
  def add_item(item, cache=[]):
      cache.append(item)
      return cache
  ```
- **验证**: 调用两次并检查第二次的返回值是否包含第一次的内容
- **修复**: `def add_item(item, cache=None): cache = [] if cache is None else cache`

### 浅拷贝导致的嵌套共享
- **症状**: 修改 copy 出的对象，原对象也被改了；`list.copy()`、`dict.copy()`、切片都只拷贝一层
- **根因**: 浅拷贝后内部元素仍是同一引用；`[[0]*3]*3` 生成的行是同一个 list
- **示例**:
  ```python
  grid = [[0] * 3] * 3   # 三行是同一个 list！
  grid[0][0] = 1         # 三行全变
  ```
- **验证**: `id(grid[0]) == id(grid[1])` 判断是否共享
- **修复**: 列表推导 `[[0]*3 for _ in range(3)]`；嵌套结构用 `copy.deepcopy`

### 返回内部可变引用
- **症状**: 调用方修改返回值后，对象内部状态被破坏
- **根因**: 直接 `return self.items` / `return self.cache`，暴露了内部容器
- **验证**: 检查返回值是否被外部直接修改后仍影响实例状态
- **修复**: 返回副本 `return list(self.items)` 或只读视图 `types.MappingProxyType`

### 可变对象做 dict 的 key / set 元素
- **症状**: 存入后查不到；或 `Unhashable type` 报错
- **根因**: 对象 hash 可变（如 list 直接做 key、自定义类 hash 依赖可变字段）
- **验证**: 存入后再 mutate，检查是否还能查到
- **修复**: 用不可变类型（tuple/frozenset/str）；自定义类重写 `__hash__` 时确保只依赖不可变字段

### 定义 __eq__ 后未定义 __hash__
- **症状**: 定义了 `__eq__` 的类放进 set/dict 报 `TypeError: unhashable type`
- **根因**: Python 规定：类一旦定义 `__eq__`，`__hash__` 会被置为 None（可变对象不可哈希），除非显式重新定义
- **示例**:
  ```python
  class User:
      def __init__(self, name): self.name = name
      def __eq__(self, other): return self.name == other.name
  users = {User("a")}   # TypeError: unhashable type: 'User'
  ```
- **验证**: 检查自定义类是否同时定义 `__eq__` 与 `__hash__`，且两者依赖同一组字段
- **修复**: 成对定义，hash 只依赖不可变字段；或改为 frozen dataclass

### 类级可变属性共享
- **症状**: 一个实例改了数据，所有实例都"跟着变"；多实例之间数据串了
- **根因**: `class Foo: items = []` 把可变对象写在类体里——它挂在类上，全部实例共享同一份；只有 `self.items = ...` 赋值才会创建实例属性
- **示例**:
  ```python
  class Cart:
      items = []             # 类属性，所有实例共享同一个 list
      def add(self, x): self.items.append(x)
  a, b = Cart(), Cart()
  a.add("x")                 # b.items 也变成了 ["x"]
  ```
- **验证**: 检查类体里是否有 list/dict/set 字面量；未做实例赋值时 `a.items is b.items` 是否为 True
- **修复**: 在 `__init__` 里初始化 `self.items = []`；确需类级共享时用不可变类型或显式 `ClassName.attr` 访问

## 2. 控制流

### 闭包延迟绑定
- **症状**: 循环里创建的 lambda/嵌套函数，全部拿到循环结束后的值
- **根因**: 闭包捕获的是变量本身，不是创建时的值；循环变量是共享的
- **示例**:
  ```python
  funcs = [lambda: i for i in range(3)]
  [f() for f in funcs]   # [2, 2, 2]，不是 [0, 1, 2]
  ```
- **验证**: 逐个调用确认返回值
- **修复**: 默认参数绑定 `lambda i=i: i`；或 functools.partial

### 异常吞没
- **症状**: 程序不报错但行为静默错误；`except:` 或 `except Exception: pass`
- **根因**: 裸 `except:` 吞掉一切，连 KeyboardInterrupt/SystemExit 这类 BaseException 子类也不例外；`except Exception` 捕获不到这两个，但 `pass` 会让其余所有常规异常静默消失
- **示例**:
  ```python
  try:
      result = api_call()
  except Exception:
      pass          # 错误完全消失，result 未定义
  ```
- **验证**: 检查 except 块里是否有日志/重新抛出/降级处理
- **修复**: 精确捕获异常类型 + 至少记日志或定义降级值；异常链用 `raise ... from e`

### 循环内修改正在遍历的集合
- **症状**: 遍历 list/dict 时删除元素，漏删或 `RuntimeError: dictionary changed size during iteration`
- **验证**: 复现遍历中 remove/pop 的场景
- **修复**: 遍历副本 `for x in list(items)`；或收集后统一删除

### 生成器一次性耗尽
- **症状**: 同一生成器被消费两次，第二次结果为空
- **根因**: 生成器/迭代器只能遍历一次；`any()` 或 `list()` 消费后再次遍历为空
- **验证**: 检查同一迭代器对象是否被多处使用
- **修复**: 需要多次遍历时用 `list()` 物化一次

### 无限递归 / 过深递归
- **症状**: `RecursionError: maximum recursion depth exceeded`
- **根因**: 缺少终止条件；或递归深度超过默认 ~1000
- **验证**: 检查递归函数的终止分支是否可能永远达不到
- **修复**: 补终止条件；或改为迭代/尾递归（Python 无 TCO，深场景必须改迭代）

### 循环变量泄漏到外部作用域
- **症状**: 循环结束后还能访问循环变量；与函数外同名变量互相污染
- **根因**: Python 3 的 for 循环变量不建独立作用域，循环结束后仍保留最后一个值
- **示例**:
  ```python
  for i in range(5):
      pass
  print(i)   # 4 —— i 泄漏到了外层作用域
  ```
- **验证**: 检查循环变量是否与循环外后续代码的变量重名、被误用
- **修复**: 循环变量用独立命名；循环外逻辑避免复用循环变量名

## 3. 并发

### 共享状态无锁修改
- **症状**: 多线程下计数不对、dict 偶发丢失 key；结果不稳定
- **根因**: 误以为 GIL 保证原子性——`count += 1` 不是原子操作；跨线程改 dict/list 无保护
- **示例**:
  ```python
  # 两个线程同时执行，可能丢更新
  self.counter += 1
  ```
- **验证**: 多线程跑大量次数看结果是否等于预期
- **修复**: `threading.Lock` / `queue.Queue` / `threading.local`

### 异步共享可变状态 / 忘记 await
- **症状**: async 代码结果错乱；协程没执行（返回 coroutine 对象警告）；共享变量在 await 点被抢占
- **根因**: await 之间任务会切换，非原子区间的共享状态无保护；漏写 await
- **验证**: 检查 `async def` 调用处是否都 await；检查 await 点之间是否有共享可变数据
- **修复**: 补齐 await；跨任务共享用 asyncio.Lock / 消息传递

### gather(return_exceptions=True) 静默吞异常
- **症状**: 子任务抛了异常但程序继续，结果里混着异常对象；调用方拿到 `Exception` 实例当正常返回值用
- **根因**: `asyncio.gather(*tasks, return_exceptions=True)` 把子任务异常包装成返回值，不抛出；调用方不逐个 `isinstance(r, Exception)` 检查就静默吞掉
- **示例**:
  ```python
  results = await asyncio.gather(*fetch_tasks, return_exceptions=True)
  # results 里可能混着 TimeoutError / ConnectionError，没人检查
  total = sum(results)   # 遇到异常实例会 TypeError 或算出错误结果
  ```
- **验证**: 检查 `return_exceptions=True` 的 gather 调用点，下游是否逐个 `isinstance(r, BaseException)` 过滤
- **修复**: 不要默认开 `return_exceptions=True`；必须开时，消费前显式过滤并记录异常：`for r in results: if isinstance(r, BaseException): log.warning("task failed: %r", r)`

### wait_for 超时取消的异常边界
- **症状**: `asyncio.wait_for` 超时后，被取消的协程内部 `CancelledError` 被 except Exception 捕获并吞掉；3.11+ 上 `TimeoutError` 与 `asyncio.TimeoutError` 别名混淆判断
- **根因**: `wait_for` 超时会向子协程注入 `CancelledError`，子协程若用 `except Exception` 会误捕（CancelledError 在 3.8+ 是 BaseException 子类，但仍可能被裸 except 吞）；3.11+ `asyncio.TimeoutError` 改为内置 `TimeoutError` 别名，旧代码 `except asyncio.TimeoutError` 仍可，但混用时易判错类型
- **验证**: 检查被 `wait_for` 包裹的协程体内是否有 `except Exception` / 裸 `except`；超时分支是否精确捕获 `TimeoutError`/`asyncio.TimeoutError`
- **修复**: 子协程内 `except asyncio.CancelledError: raise`（先重抛再处理其它异常）；超时分支用 `except (TimeoutError, asyncio.TimeoutError)` 兼容 3.10/3.11+

### TaskGroup（3.11+）取消与异常组交织
- **症状**: `async with asyncio.TaskGroup()` 内一个任务抛错，其余任务被取消，取消又可能抛 `CancelledError`，最终 `ExceptionGroup` 里混着原始异常 + 取消异常，定位根因困难
- **根因**: TaskGroup 的"任一失败即取消其余"语义会放大异常数量；被取消任务若在 `finally` 里又抛新异常会进 suppressed；与 `ExceptionGroup` 嵌套时定位困难
- **示例**:
  ```python
  async with asyncio.TaskGroup() as tg:
      tg.create_task(fetch_a())
      tg.create_task(fetch_b())   # fetch_b 抛 ValueError → fetch_a 被取消
  # 退出时抛 ExceptionGroup(ValueError, CancelledError) —— 真正的根因被淹没
  ```
- **验证**: 检查 TaskGroup 内任务是否都做了精确异常处理；`finally` 块是否可能抛新异常；解析 ExceptionGroup 时是否区分根因异常与取消副作用
- **修复**: 子任务内部精确捕获并转换自己的异常（避免蔓延）；不要在 `finally` 里抛；解析报错时先跑 `scripts/parse_traceback.py` 拿到异常组扁平化结果，定位非 CancelledError 的根因

### 事件循环内同步阻塞调用
- **症状**: async 服务在某个慢请求期间整体卡死；其他协程的定时器、心跳、响应全部停摆
- **根因**: `async def` 里直接调用同步阻塞函数（`requests.get`、`time.sleep`、重 CPU 计算）——同步调用不让出控制权，事件循环被独占，所有并发协程只能排队等它返回
- **示例**:
  ```python
  async def handler(req):
      data = requests.get(url, timeout=5)   # 阻塞整个事件循环最长 5 秒
      time.sleep(1)                          # 同理
  ```
- **验证**: 检查 `async def` 函数体内是否出现同步阻塞调用（requests / urllib / socket / time.sleep / 重计算循环）；并发场景下其他请求是否被连带卡住
- **修复**: 换异步客户端（`httpx.AsyncClient` / `aiohttp`）；必须用同步库时丢线程池 `await asyncio.to_thread(blocking_call)`；`time.sleep` 换 `asyncio.sleep`

## 4. 资源与 I/O

### 资源未关闭
- **症状**: 文件句柄/连接泄漏，Windows 上报"文件被占用"，长时间运行 OOM
- **根因**: open/connect/cursor 后无 finally 或无 with
- **验证**: 检查 try/except 路径上是否每个分支都释放
- **修复**: `with open(...) as f:`、连接用 contextlib.closing 或自定义上下文管理器

### 请求无超时
- **症状**: 第三方服务挂起时程序永久阻塞；线程池被占满
- **根因**: `requests.get(url)` 不带 timeout，默认无限等待
- **验证**: 检查所有网络调用是否设了 timeout
- **修复**: `requests.get(url, timeout=5)`；asyncio 用 `asyncio.wait_for`

### 文件编码不一致
- **症状**: 中文乱码；`UnicodeDecodeError`；写文件后再读不一致
- **根因**: `open()` 不指定 encoding，依赖平台默认（Windows 上是 GBK，Linux 是 UTF-8）
- **验证**: 检查跨平台部署的读写路径
- **修复**: 显式 `open(path, encoding="utf-8")`

### 无时区 datetime 与 naive/aware 混用
- **症状**: 线上时间差 8 小时；`TypeError: can't compare offset-naive and offset-aware datetimes`
- **根因**: `datetime.now()` 返回 naive datetime；naive 与 aware 实例直接比较/相减抛 TypeError；与 UTC 时间存储比较出错
- **示例**:
  ```python
  naive = datetime.now()                      # 本地 naive
  aware = datetime.now(timezone.utc)          # UTC aware
  aware - naive                               # TypeError: can't compare offset-naive...
  ```
- **验证**: 检查所有 now()/utcnow() 使用点是否有时区；同一条运算链上的 datetime 是否同为 naive 或同为 aware
- **修复**: 统一 `datetime.now(timezone.utc)`（aware）；存 UTC，展示时转本地；混用点先 `.astimezone()` 对齐

## 5. 数值与类型

### 浮点比较
- **症状**: `0.1 + 0.2 == 0.3` 为 False；金额计算出现 0.30000000000000004
- **验证**: 检查 `==`/`!=` 直接比较浮点的位置；金额类是否用了 float
- **修复**: 金额用 `Decimal`；比较用 `math.isclose(a, b, rel_tol=1e-9)`

### numpy/ctypes 整数溢出
- **症状**: 大数相加变负数或截断（numpy int32/int64 会溢出，Python 原生 int 不会）
- **根因**: 把 numpy 数值类型当成 Python int 用；uint 转 int 出错
- **验证**: 检查 dtype 隐式转换位置；dtype 是否可能容纳不下实际数据
- **修复**: 显式 `int(x)` 提升到 Python int；选足够大的 dtype；启用 `np.seterr(over='raise')`

### str 与 bytes 混用
- **症状**: `TypeError: can't concat str to bytes`；或 encode/decode 错位
- **根因**: 一部分代码用 str、一部分用 bytes（如 urllib 返回值、socket、subprocess 输出）
- **验证**: 检查边界处的拼接/比较/切片是否统一
- **修复**: 在边界统一转码：`data.decode("utf-8")` 或 `text.encode("utf-8")`

### is 误用于值比较
- **症状**: 小整数/短字符串比较"有时对有时错"；`is` 判断相等失败
- **根因**: `is` 比较对象身份而非值；Python 缓存 -5~256 的小整数与部分字符串常量，超出范围每次创建新对象——结果依赖解释器实现细节
- **示例**:
  ```python
  a, b = 1000, 1000
  a is b        # False（超出小整数缓存范围）
  ```
- **验证**: 检查 `is`/`is not` 是否用于值比较；除 None/True/False 外是否误用
- **修复**: 值比较一律 `==`/`!=`；`is` 只用于 `is None`、单例、类型身份判断

## 6. 安全

- **注入**: SQL 字符串拼接（`f"SELECT ... WHERE id = {x}"`）、subprocess 用 `shell=True` 拼接命令 → 参数化查询 / `subprocess.run(cmd_list)` 数组形式
- **动态执行**: `eval()` / `exec()` 处理不可信输入、`pickle.load()` 不可信数据 → 换成白名单解析（json/ast.literal_eval/安全反序列化）
- **ReDoS**: 用户可控输入喂给复杂正则（嵌套量词 `(a+)+`）→ 加输入长度限制 + 超时
- **路径穿越**: `open(os.path.join(dir, user_input))` 未校验 `..` → 用 `os.path.realpath` 并验证前缀
- **敏感信息**: 日志打印密码/token/密钥；异常消息含 SQL → 脱敏

详见 `security-checklist.md` 完整清单。

## 使用提示
- 语言无关的模式（空引用、资源泄漏、边界条件、异常吞没）对 Java 项目同样适用，可交叉参考
- 如果输入只有报错没有代码，先跑 `scripts/parse_traceback.py` 拿到根因链，再回来对照本清单定位
