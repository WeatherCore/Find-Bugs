# Java Bug Patterns

按类目逐项核对。每条先看"症状"是否匹配，再看"示例"确认，最后做"验证"三查（位置可定位 / 未被后续代码处理 / 未被测试覆盖）才计入报告。

## 1. 空值与类型陷阱

### NPE（空指针）
- **症状**: `NullPointerException`；程序偶发崩溃
- **根因**: 方法返回 null 未判空即调用；链式调用 `a.getB().getC()` 中间某环为 null；集合 `get()` 返回 null
- **示例**:
  ```java
  String name = userMap.get(id).getName();  // get 返回 null 时崩
  ```
- **验证**: 追踪每个取值来源能否为 null；map 的 get 返回 null 与"无此 key"无法区分
- **修复**: `Objects.requireNonNull` / Optional 链式 / 判空兜底；`map.getOrDefault` + 明确 null 语义

### 自动拆箱 NPE
- **症状**: 报 NPE 但代码里看不到 null 判断；比较 `Integer` 与 `int` 时崩
- **根因**: `Integer` 为 null 时参与算术/比较/赋值给 `int`，自动拆箱抛 NPE
- **示例**:
  ```java
  Integer count = cache.get(key);  // null
  if (count > 0) { ... }           // 拆箱 NPE
  ```
- **验证**: 检查所有包装类型参与运算/比较的位置
- **修复**: 先用 `count == null` 判空再拆箱；`Objects.equals` 比较

### 字符串用 == 比较
- **症状**: 内容相同但比较失败；字符串常量能过、动态拼接的不行
- **根因**: `==` 比较引用；字面量走常量池（-128~127 的 Integer 同理有缓存）
- **验证**: 检查 String/Integer/Long 的 `==` 比较点
- **修复**: 字符串一律 `equals`；包装类型用 `Objects.equals`

### split 参数当普通字符串用
- **症状**: `"a.b.c".split(".")` 得到空数组；IP/版本号拆分结果不对
- **根因**: `split` 参数是正则表达式，`.` 匹配任意字符；`|`、`*`、`?` 等元字符同理
- **示例**:
  ```java
  String[] parts = "192.168.0.1".split(".");  // 长度为 0！
  ```
- **验证**: 检查 split 参数是否含正则元字符（. | * + ? ( ) [ ] { } ^ $ \）
- **修复**: `split("\\.")` 或 `split(Pattern.quote("."))`；简单场景可用 StringTokenizer

### BigDecimal 用 equals / 构造用 double
- **症状**: `new BigDecimal(0.1)` 得到 0.1000000000000000055511…；`scale` 不同导致 equals 不等
- **根因**: BigDecimal 用 double 构造引入二进制误差；`1.0` 与 `1.00` 的 equals 为 false
- **验证**: 金额计算是否用 `new BigDecimal(double)`；比较是否用 equals
- **修复**: `new BigDecimal("0.1")` 字符串构造；比较用 `compareTo`，禁止用 equals

### equals/hashCode 契约破坏
- **症状**: 对象放进 HashSet/HashMap 后查不到；两个 equals 相等的对象 hash 不同
- **根因**: 只实现 equals 不实现 hashCode，或两者依赖的字段不一致；hashCode 依赖可变字段
- **验证**: 检查自定义类的 equals/hashCode 是否成对、是否使用同一组字段
- **修复**: 统一用相同字段；hashCode 只依赖不可变字段；用 IDE/工具生成

## 2. 集合与可变性

### ConcurrentModificationException
- **症状**: 遍历集合时增删元素抛异常
- **根因**: for-each 迭代中 `list.remove()` / `map.put()`；迭代器未同步
- **示例**:
  ```java
  for (String s : list) {
      if (s.isEmpty()) list.remove(s);  // 崩溃
  }
  ```
- **验证**: 检查遍历体内的结构性修改
- **修复**: 迭代器的 `iterator.remove()`；`removeIf`；收集后统一删

### 暴露内部集合引用
- **症状**: 外部拿到 `getItems()` 后直接 clear/add，对象内部状态被破坏
- **根因**: `return this.items` 返回了可变内部容器
- **验证**: 检查 getter 返回的容器是否被外部修改
- **修复**: 返回 `Collections.unmodifiableList(this.items)` 或拷贝副本

### 比较器违反传递性
- **症状**: 排序结果不稳定；`TreeMap`/`Collections.sort` 行为异常；`Comparison method violates its general contract`
- **根因**: compare 返回值不满足反对称/传递性（如只比较了 A>B 和 A==B，漏了其他关系）
- **验证**: 检查 compare 是否覆盖所有两两关系且一致
- **修复**: 用 `Comparator.comparing(...).thenComparing(...)` 链式；严禁在 comparator 里做有副作用计算

### 数组/列表越界与 off-by-one
- **症状**: `IndexOutOfBoundsException` / `ArrayIndexOutOfBoundsException`
- **根因**: 循环 `<` 写成 `<=`；用 `list.size()` 当索引直接访问；空集合取 `get(0)`
- **验证**: 检查所有索引访问与循环边界
- **修复**: 遍历用增强 for / stream；访问前判 `!isEmpty()`

### Arrays.asList 的固定大小陷阱
- **症状**: `list.add(...)` 抛 `UnsupportedOperationException`；`asList(int[])` 取出的元素类型是 int[] 而不是 int
- **根因**: `Arrays.asList` 返回固定大小的内部 ArrayList（不支持增删）；基本类型数组不自动装箱为元素
- **示例**:
  ```java
  List<String> list = Arrays.asList("a", "b");
  list.add("c");                                    // UnsupportedOperationException
  List<int[]> bad = Arrays.asList(new int[]{1, 2}); // 元素是 int[]，不是 Integer
  ```
- **验证**: 检查 asList 结果是否被 add/remove/set 之外的结构性修改；是否把基本类型数组直接传 asList
- **修复**: 可变场景 `new ArrayList<>(Arrays.asList(...))`；基本类型用 `Arrays.stream(arr).boxed().toList()`

## 3. 并发

### 线程安全类误用
- **症状**: 多线程下 HashMap 丢数据/死循环、SimpleDateFormat 时间错乱、ArrayList 越界
- **根因**: 非线程安全类被多线程共享；SimpleDateFormat 的 calendar 字段非线程安全
- **验证**: 检查 static/实例字段中的集合与格式化器是否跨线程共享且无同步
- **修复**: `ConcurrentHashMap` / `CopyOnWriteArrayList`；SimpleDateFormat 用 `ThreadLocal` 或 `DateTimeFormatter`（线程安全）

### 双重检查锁未用 volatile
- **症状**: 单例偶发返回未完全初始化的实例；多线程读不一致
- **根因**: double-checked locking 中共享字段无 volatile，重排序导致半初始化对象可见
- **验证**: 检查懒加载单例的字段是否 volatile
- **修复**: 字段加 volatile；或直接用 `enum` 单例 / `Initialization-on-demand holder`

### 静态可变状态（Web 应用）
- **症状**: 一个请求改了状态，其他用户受影响；数据串号
- **根因**: static 字段/static HashMap 在 Servlet/Controller 多请求间共享且被写入
- **验证**: 检查 static 字段是否被非只读使用
- **修复**: 状态放请求/会话作用域；static 只放不可变配置（final + 不可变类型）

### 事务并发问题
- **症状**: 并发下超卖/重复扣款；`@Transactional` 但数据仍不一致
- **根因**: 无锁/无版本号的先查后写（lost update）；隔离级别不当；长事务持有锁
- **验证**: 检查"读-判断-写"的竞态窗口是否有锁或乐观锁
- **修复**: 乐观锁 `@Version`；悲观锁 `SELECT ... FOR UPDATE`；缩短事务

### ThreadLocal 线程池不清理
- **症状**: 线程池场景下请求间数据串号（看到别人的登录态/traceId）；长时间运行内存缓慢增长
- **根因**: 线程复用时 ThreadLocal 残留上一次请求的值；条目的 value 是强引用，线程不死就不释放
- **示例**:
  ```java
  static ThreadLocal<User> CURRENT = new ThreadLocal<>();
  void handle(Request req) {
      CURRENT.set(req.user);   // 用完没 remove，线程归还池后残留给下一个请求
  }
  ```
- **验证**: 检查每个 ThreadLocal.set 是否有 finally 里的 remove 配对；所在线程是否来自线程池
- **修复**: `try { CURRENT.set(u); ... } finally { CURRENT.remove(); }`；或改用框架的请求上下文并确认其生命周期管理

### volatile 可见性（忙等标志）
- **症状**: `while (!stop)` 的工作线程永不退出；一个线程改了标志位，另一个线程"看不见"
- **根因**: 普通 boolean 字段的写不保证对其他线程立即可见（JMM 允许工作内存缓存与重排序），忙等循环可能永远读到旧值
- **示例**:
  ```java
  private boolean stop;                        // 缺 volatile
  public void run() { while (!stop) { ... } }  // 可能永不退出
  ```
- **验证**: 检查跨线程读写的标志/配置字段是否 volatile；是否用 synchronized 或原子类保护
- **修复**: 字段加 `volatile`；计数用 `AtomicInteger`；复合状态用锁或原子引用

## 4. 资源与 I/O

### 资源泄漏
- **症状**: 连接数打满、句柄耗尽、`Too many open files`、连接池耗尽
- **根因**: Connection/Statement/ResultSet/Stream/Reader 在异常路径上未关闭
- **验证**: 检查 try 块的每个退出路径（含 catch）是否都释放
- **修复**: 一律 try-with-resources；DB 用连接池并设连接超时

### try-with-resources 关闭顺序与依赖
- **症状**: `Connection` 先关了，`Statement`/`ResultSet` 关闭时报 `Statement is closed`；或 ResultSet 关闭异常导致 Connection 关闭被跳过
- **根因**: try-with-resources 按**声明逆序**关闭，但资源间有依赖：`ResultSet` 依赖 `Statement`，`Statement` 依赖 `Connection`。如果声明顺序写反（Connection 在前、ResultSet 在后），关闭时会先关 ResultSet 再关 Connection（正确）；但若在 try 块内手动关闭了某个依赖，关闭期再关依赖方会报错。多个资源时**任一关闭抛异常会抑制后续关闭**（被加到 suppressed，参见解析器对 Suppressed 的处理）
- **示例**:
  ```java
  // 依赖顺序声明：Connection → Statement → ResultSet
  try (Connection c = ds.getConnection();
       Statement s = c.createStatement();
       ResultSet rs = s.executeQuery(sql)) {
      // 关闭顺序是 rs → s → c（逆序，正确）
  }
  // 若 try 块内提前 c.close()，退出时 rs.close() 报 "Statement is closed"
  ```
- **验证**: 检查多资源 try-with-resources 的声明顺序是否与依赖顺序一致（外层资源先声明）；try 体内是否提前手动 close 了某个依赖资源；ResultSet/Statement/Connection 是否被传到外部持有（脱离 try 作用域后被关闭）
- **修复**: 严格按依赖顺序声明（Connection → Statement → ResultSet）；禁止在 try 体内手动 close；资源不要外泄出 try 块；若必须传出去，改用连接池的 `unwrap`/`close` 语义并文档化

### 文件路径/资源路径写死
- **症状**: 换环境（打包/部署）后文件找不到；`FileNotFoundException`
- **根因**: `new File("config.xml")` 依赖相对路径；未用 classpath 资源
- **验证**: 检查硬编码路径与工作目录假设
- **修复**: `getResourceAsStream("/config.xml")`；配置文件放 classpath

### 循环内 String += 拼接
- **症状**: 拼接大数据量字符串时内存暴涨、GC 频繁、接口响应慢
- **根因**: String 不可变，`+=` 每次创建新对象，循环 n 次产生 O(n²) 拷贝
- **示例**:
  ```java
  String sql = "";
  for (int id : ids) sql += "'" + id + "',";   // O(n²)
  ```
- **验证**: 检查循环体内的字符串拼接；大数据量聚合/日志场景
- **修复**: `StringBuilder.append()`；SQL 用 IN 参数占位符批量

## 5. 数值与时间

### 整数溢出
- **症状**: 大数相乘变负数；时间戳/ID 计算错误
- **根因**: `int` 运算溢出（如 `1000 * 60 * 60 * 24 * 365`）；毫秒时间戳超 int 范围
- **示例**:
  ```java
  int delay = 24 * 60 * 60 * 1000;       // 尚可
  long days = 24 * 60 * 60 * 1000L * 365; // 必须显式 L
  ```
- **验证**: 检查 int 运算中可能超 2^31 的位置；时间戳是否用 long
- **修复**: 常量加 `L`；关键运算前转 long；用 `Math.multiplyExact`

### 时间 API 混用与时区
- **症状**: 时间差 8 小时；`java.util.Date` 与 `LocalDateTime` 互转出错
- **根因**: `SimpleDateFormat` 默认时区；`Date` 内部是 UTC 但打印用本地时区；新旧 API 混用
- **验证**: 检查所有日期解析/格式化的时区指定；比较是否在同一时区语义下
- **修复**: 统一 `java.time`；格式化显式 `.withZone(ZoneId.of("Asia/Shanghai"))`；DB 存 UTC 或带时区类型

### BigDecimal.divide 无舍入模式
- **症状**: 除不尽时抛 `ArithmeticException: Non-terminating decimal expansion`；只在特定数值触发，测试难以覆盖
- **根因**: `divide` 不带 scale/RoundingMode 时，商是无限小数就直接抛异常（如 `1/3`）
- **示例**:
  ```java
  BigDecimal avg = total.divide(new BigDecimal("3"));   // total=10 时抛异常
  ```
- **验证**: 检查所有 divide 调用是否指定 scale + RoundingMode
- **修复**: `total.divide(n, 2, RoundingMode.HALF_UP)`

## 6. 异常处理

### 空 catch / 吞异常
- **症状**: 错误不报但功能失效；排错无从下手
- **根因**: `catch (Exception e) { }` 或只打印不处理；catch 后继续用未初始化变量
- **验证**: 检查 catch 块是否有日志、重新抛出、降级处理
- **修复**: 至少 `log.error("...", e)`；精确捕获；异常链用 `throw new XxxException("...", e)`

### 日志打敏感信息
- **症状**: 日志里出现密码/Token/卡号
- **根因**: `log.info("login user=" + user)` 直接打对象 toString 或敏感字段
- **验证**: 检查日志语句引用的字段
- **修复**: 脱敏工具/只打 ID 不打印敏感字段

### switch 分支穿透（fall-through）
- **症状**: 匹配一个 case 却执行了后续所有 case；状态被连带修改、日志多打
- **根因**: case 块末尾漏 break/return/throw，执行流穿透到下一个 case
- **示例**:
  ```java
  switch (type) {
      case 1: doA();        // 漏 break
      case 2: doB();        // type=1 时 doB 也被执行
      default: doC();
  }
  ```
- **验证**: 检查每个 case 块是否以 break/return/throw 结尾
- **修复**: 每个 case 加 break/return；故意穿透必须显式注释 `// fall through`（仅限共享逻辑的空 case）

### CompletableFuture 吞异常
- **症状**: 异步链失败后无任何日志；调用方拿到 null 或永久等待
- **根因**: `supplyAsync(...)` 不接 `exceptionally`/`handle`/`whenComplete`，异常存进 future 后无人消费；只有 `thenApply` 系列的链不会触发异常处理；裸 `get()` 还可能无限阻塞
- **示例**:
  ```java
  CompletableFuture.supplyAsync(() -> callRemote())
      .thenApply(this::process);        // callRemote 抛异常 → 静默丢失
  ```
- **验证**: 检查每条 CompletableFuture 链的终点是否有 exceptionally / handle / whenComplete，或 join/get 外有异常处理
- **修复**: 链尾加 `.exceptionally(e -> { log.error("async failed", e); return fallback; })`；`get(timeout, unit)` 带超时

## 7. 框架特定（Spring）

### Bean 单例持有可变成员
- **症状**: 多请求共享状态、数据串号
- **根因**: 默认单例 Bean 里有非线程安全的可变字段（HashMap、List、计数器）
- **验证**: 检查 @Service/@Component/@Controller 的实例字段是否在方法间被写入
- **修复**: 状态移出 Bean；注入线程安全组件；方法内局部变量

### @Transactional 自调用失效
- **症状**: 同 Class 内 A 方法调 @Transactional 的 B 方法，事务没生效（不回滚）
- **根因**: Spring 事务走 AOP 代理，`this.b()` 绕过代理
- **验证**: 检查 @Transactional 方法是否被同类内部直接调用
- **修复**: 拆到另一个 Bean 注入调用；或自注入代理

### 懒加载 NPE / 循环依赖
- **症状**: 启动报循环依赖或运行期字段为 null
- **根因**: `@Lazy` 使用不当；构造器循环依赖
- **验证**: 检查字段注入的 Bean 是否可能未初始化
- **修复**: 构造器注入 + 拆依赖；@Lazy 用于解决循环依赖时注意 NPE

## 8. 安全

- **SQL 注入**: JDBC/MyBatis `${}` 拼接用户输入 → 参数化 `#{}` / `PreparedStatement`
- **反序列化**: `ObjectInputStream.readObject()` 处理不可信数据（不设白名单）→ 换 JSON 或加 `ObjectInputFilter`
- **命令注入**: `Runtime.exec(String)` 拼接 / `ProcessBuilder` 数组传 shell 语法 → 数组形式传参，禁 shell 解释
- **路径穿越**: 用户输入拼路径未归一化 → `Paths.get(base).normalize()` 并校验前缀
- **XXE**: XML 解析未禁用外部实体 → 禁用 `DOCTYPE`/外部实体
- **XSS**: 前端未转义用户输入、`th:utext` 误用 → 模板默认转义，禁用 v-html 式输出

详见 `security-checklist.md` 完整清单。

## 使用提示
- 语言无关的模式（空引用、资源泄漏、边界条件、异常吞没）对 Python 同样适用，可交叉参考
- 报错信息含 stack trace 时，先跑 `scripts/parse_traceback.py` 拿到 Caused by 根因链，再对照本清单
