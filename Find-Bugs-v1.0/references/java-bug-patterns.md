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

## 4. 资源与 I/O

### 资源泄漏
- **症状**: 连接数打满、句柄耗尽、`Too many open files`、连接池耗尽
- **根因**: Connection/Statement/ResultSet/Stream/Reader 在异常路径上未关闭
- **验证**: 检查 try 块的每个退出路径（含 catch）是否都释放
- **修复**: 一律 try-with-resources；DB 用连接池并设连接超时

### 文件路径/资源路径写死
- **症状**: 换环境（打包/部署）后文件找不到；`FileNotFoundException`
- **根因**: `new File("config.xml")` 依赖相对路径；未用 classpath 资源
- **验证**: 检查硬编码路径与工作目录假设
- **修复**: `getResourceAsStream("/config.xml")`；配置文件放 classpath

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
