# Security Checklist

涉及认证、输入解析、数据库、网络、反序列化、XML/JSON 解析、命令执行的代码，逐项核对。每项确认"已检查且干净"或"发现问题"，不允许跳过。

## 注入
- [ ] SQL 注入：所有 SQL 是否参数化（PreparedStatement / ORM 参数绑定），无字符串拼接
- [ ] 命令注入：subprocess/Runtime.exec/ProcessBuilder 是否数组传参，禁 shell=True / shell 解释
- [ ] 模板注入：模板引擎是否对用户内容做转义（`{{ }}` 默认转义、`{% autoescape %}` 状态）
- [ ] 路径穿越：用户可控路径是否归一化并校验真实前缀
- [ ] XXE：XML 解析是否禁用外部实体与 DTD

## 认证与会话
- [ ] 受保护操作是否都有鉴权检查（不只检查"是否登录"，还有"是否有权限"）
- [ ] IDOR：资源访问是否校验归属（`order.getUserId() == currentUser.getId()`）
- [ ] 会话：token 是否存 HttpOnly+Secure Cookie；是否有过期时间
- [ ] 密码：是否用 bcrypt/argon2 等慢哈希，禁用 MD5/SHA1 裸存
- [ ] **CSRF**：写操作是否校验 CSRF token（SameSite=Lax/Strict 默认 + 双提交 token 或 Origin/Referer 校验）；API 若走 Cookie 鉴权必须防 CSRF，纯 Bearer token 不受影响但仍建议校验 Origin
- [ ] **会话固定**：登录后是否 rotate session id（防 session fixation）

## 请求伪造与重放
- [ ] **SSRF**：服务端发起的 URL（webhook 回调、URL 抓取/预览、头像代理、内部 API 调用）是否走白名单（域名/IP 段）；是否拦截内网地址（127.0.0.1/10.x/172.16-31.x/192.168.x/169.254.x/.local/元数据服务 169.254.169.254）；是否禁用重定向跟随或对重定向目标二次校验
- [ ] **重放攻击**：关键写操作（支付/转账/下单）是否带 nonce + timestamp + 签名；服务端是否缓存 nonce 拒重复；timestamp 窗口是否合理（5-15 分钟）
- [ ] **开放重定向**：`redirect?next=URL` 参数是否校验白名单（禁 `//evil.com`、`\\evil.com`、`javascript:`、相对路径穿越）
- [ ] **HTTP 请求拆分/ smuggling**：用户可控 header（含 CRLF）是否过滤 `\r\n`；外部 URL 是否允许非预期 scheme（`file://`、`gopher://`、`dict://`）

## 反序列化与动态执行
- [ ] Python: pickle/yaml.load 是否处理不可信输入
- [ ] Java: ObjectInputStream.readObject 是否设 ObjectInputFilter 白名单
- [ ] Python: eval/exec 是否出现在不可信数据路径上
- [ ] Java: Java 反射 + 用户输入是否可能被利用

## 数据与泄露
- [ ] 日志/异常消息是否含密码、token、密钥、卡号、身份证号（脱敏）
- [ ] 错误响应是否暴露堆栈、SQL、内部路径
- [ ] 加密：随机数是否用安全随机（secrets / SecureRandom，禁用 random 做安全用途）；算法是否现代（禁 DES/MD5）

## 可用性（DoS）
- [ ] 用户可控大小是否无上限（超大上传、无限正则回溯、未分页查询）
- [ ] 外部调用是否有超时与重试上限
- [ ] 并发共享资源是否有锁/限流

## 业务逻辑安全
- [ ] 金额/库存等"读-判断-写"是否有竞态保护（锁/乐观锁）
- [ ] 状态机是否存在非法跳转（如已支付订单可再次支付）
- [ ] 数值运算是否存在溢出/精度问题（Java int 溢出、Python float 金额）

## 输出优先级
- 报告时：**Critical（可直接利用/数据泄露/提权）> High（特定条件下可利用）> Medium（需组合利用）> Low（加固建议）**
- 无安全问题的代码明说"安全项已核对，未发现可利用点"，不要为了凑数报问题
