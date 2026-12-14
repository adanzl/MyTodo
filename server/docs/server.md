# 服务器

## 命令别名

```shell
vim ~/.bashrc

添加
alias cd_todo='cd /mnt/data/project/MyTodo'
alias tail_todo='cd /mnt/data/project/MyTodo && tail -f server/logs/app.log'
alias npx_build='cd /mnt/data/project/MyTodo && git pull && npx npm run build && npx cap copy'
alias up_todo='cd /mnt/data/project/MyTodo && git pull && sudo systemctl restart my-todo && tail -f server/logs/app.log'
alias up_front='cd /mnt/data/project/MyTodo/server && git pull && node deploy/deploy_front.js'

生效
source ~/.bashrc
```

## app 依赖

> conda activate flask_env
> pip3 install -r requirements.txt

## app 服务

> `sudo vim /etc/systemd/system/my-todo.service`
> `sudo systemctl restart my-todo`
> 本地调试 运行 main.py

## 配置 natapp

`cat /opt/natapp/logs/natapp_web.log`

`sudo vim /opt/natapp/config_web.ini`

`sudo vim /etc/systemd/system/natapp_web.service`

`sudo systemctl restart natapp_web`

## 配置 nginx

`sudo vim /etc/nginx/sites-available/default`

`sudo nginx -s reload`

## 配置证书

### 安装

```text
sudo apt install -y python3-certbot-nginx
-- acme.sh 续期（兼容网页申请的证书，更灵活
curl https://get.acme.sh | sh -s email=adanzl@163.com
source ~/.bashrc
```

### 查看证书状态

`sudo certbot certificates`

### 手动续期

```text

网页续期 https://app.zerossl.com/certificates

测试续期 `sudo certbot certonly --dry-run \
  --preferred-challenges dns-01 \
  --manual \
  -d leo-dify.tbit.xin`
实际续期 `sudo certbot certonly \
  --preferred-challenges dns-01 \
  --manual \
  -d leo-dify.tbit.xin`

添加对应 TXT 记录 主机记录：_acme-challenge.leo-dify，记录值：终端输出的字符串
验证 dig TXT _acme-challenge.leo-dify.tbit.xin +short
回车
续期后重启 Web 服务
```

### 配置目录

ls /etc/letsencrypt/renewal/

### Standalone 模式（适用于 HTTP 端口无法对外访问的情况）

由于服务器只有 HTTPS 端口对外，HTTP-01 验证需要在申请/续期时临时停止 nginx，让 certbot 监听端口 80：

```bash
sudo pip3 install certbot

# 申请证书（需要临时停止 nginx）
sudo systemctl stop nginx
 # 指定使用 DNS-01 验证
sudo certbot certonly --manual \
  --preferred-challenges dns \
  -d leo-dify.91svip.eu.cc \
  -m adanzl@163.com \
  --agree-tos \
  --no-eff-email

sudo systemctl start nginx

自签名证书
# 生成自签名证书，有效期365天，指定域名
openssl req -x509 -newkey rsa:4096 \
    -keyout /etc/ssl/self-signed/leo-dify.91svip.eu.cc.key \
    -out /etc/ssl/self-signed/leo-dify.91svip.eu.cc.crt \
    -days 365 -nodes -subj "/CN=leo-dify.91svip.eu.cc"

ZeroSSL
https://app.zerossl.com/certificate/install/4c89197ed7b20efbae0ba58ee02ae68b
EAB KID: jV94BfaI4s-ZpAAkf5PfRw
EAB HMAC Key: 7Stm-rnNin8zvhh-9gl4oUjDLG5ckB_lRs0wbLUCpNzKcfVhvjvVoxyKlElN38YkvLcQNqMsvguFv2vNcGbrQQ

sudo certbot renew --dry-run --server https://acme.zerossl.com/v2/DV90 \
    --eab-kid jV94BfaI4s-ZpAAkf5PfRw \
    --eab-hmac-key 7Stm-rnNin8zvhh-9gl4oUjDLG5ckB_lRs0wbLUCpNzKcfVhvjvVoxyKlElN38YkvLcQNqMsvguFv2vNcGbrQQ

# 续期时也需要临时停止 nginx
# 可以配置 pre-hook 和 post-hook 自动处理
安装证书
合并证书  cat ca_bundle.crt >> certificate.crt
配置nginx

    ssl                  on;
    ssl_certificate      /etc/ssl/certificate.crt;
    ssl_certificate_key  /etc/ssl/private.key;
```

### 配置自动续期（Standalone 模式）

编辑续期配置文件 `/etc/letsencrypt/renewal/leo-dify.tbit.xin.conf`，在 `[renewalparams]` 部分添加：

```ini
pre_hook = systemctl stop nginx
post_hook = systemctl start nginx
deploy_hook = nginx -t && nginx -s reload
```

或者使用命令行更新：

```bash
sudo certbot renew --pre-hook "systemctl stop nginx" --post-hook "systemctl start nginx" --deploy-hook "nginx -t && nginx -s reload"
```

> 注意：Standalone 模式在续期时会短暂停止 nginx（通常几秒钟），请确保可以接受短暂的服务中断。

## 重启 code-server

`sudo systemctl restart code-server@leo`

`sudo systemctl daemon-reload`

## 打包

```bash
git pull
npx npm run build -- --mode=production
npx capawesome apps:liveupdates:generatemanifest --path dist
npx cap copy
```

## OpenFrp

### docker

```bash
# ssh channel
docker run -d --name frpc_ssh \
    -v /var/run/docker.sock:/var/run/docker.sock \
    --restart unless-stopped --dns 223.5.5.5 \
    openfrp/frpc:latest \
    -u 9266c2d09e67a0b3a243ce228e77146f \
    -p 1209445

```

## portainer

创建了用于存储 Portainer 数据的卷 portainer_data

```bash
docker volume create portainer_data
```

拉取并启动 docker

```bash
docker run -d -p 9000:9000 --name portainer \
    --restart=always \
    -v /var/run/docker.sock:/var/run/docker.sock \
    -v portainer_data:/data \
    portainer/portainer-ce
```

## redis-insight

创建了用于存储数据的卷 redis_insight

```bash
docker volume create redis_insight
```

拉取并启动 docker

```bash
docker run -d -p 9001:5540 --name redis_insight \
    --restart=always \
    -v redis_insight:/data \
    -e "RI_PROXY_PATH=redis_insight" \
    -e "RI_LOG_LEVEL=http" \
    redis/redisinsight:latest
```

## cloud-beaver

<https://github.com/dbeaver/cloudbeaver/wiki/CloudBeaver-Community-deployment-from-docker-image>

## redis

配置文件 /mnt/data/redis/redis-stack.conf

数据文件 /mnt/data/redis/data

```bash
docker run -d -p 6379:6379 --name redis_stack \
    --restart=always \
    -v /mnt/data/redis/redis-stack.conf:/redis-stack.conf  \
    -v /mnt/data/redis/data:/data \
    redis/redis-stack-server:latest
```

## MySQL

配置文件 /mnt/data/mysql/conf

数据文件 /mnt/data/mysql/data

日志文件 /mnt/data/mysql/logs

```bash
docker run -d -p 8002:3306 --name mysql --restart=always \
    -v /mnt/data/mysql/conf:/etc/mysql/conf.d \
    -v /mnt/data/mysql/logs:/logs \
    -v /mnt/data/mysql/data:/var/lib/mysql \
    -e MYSQL_ROOT_PASSWORD='!Zhao575936' mysql:5.7.44
```

## DBGate

```bash
docker run -d -it -p 8003:3000 --name DBGate --restart=always \
    -v /mnt/data/project/MyTodo/server/data.db:/home/my_todo.db \
    -v /mnt/data/project/video_factory/data/data.db:/home/video_factory.db \
    -e LOGIN=leo \
    -e PASSWORD=\!Zhao575936 \
    -e CONNECTIONS=con1,con2,con3 \
    -e LABEL_con1=MYSQL \
    -e SERVER_con1=192.168.50.172 \
    -e USER_con1=leo \
    -e PORT_con1=8002 \
    -e PASSWORD_con1=H^12345678 \
    -e ENGINE_con1=mysql@dbgate-plugin-mysql \
    -e LABEL_con2=my_todo \
    -e FILE_con2=/home/my_todo.db \
    -e ENGINE_con2=sqlite@dbgate-plugin-sqlite \
    -e LABEL_con3=video_factory \
    -e FILE_con3=/home/video_factory.db \
    -e ENGINE_con3=sqlite@dbgate-plugin-sqlite \
    dbgate/dbgate:latest
```

## funASR online

```bash
# 拉取镜像
docker pull registry.cn-hangzhou.aliyuncs.com/funasr_repo/funasr:funasr-runtime-sdk-online-cpu-0.1.12
# 创建模型文件夹
mkdir -p /mnt/data/funasr/models
# 运行容器
# cSpell: disable-next-line
docker run -p 9095:10095 -itd -w /workspace/FunASR/runtime --privileged=true \
    --name funASR_online --restart=always \
    -v /mnt/data/funasr/models:/workspace/models \
    registry.cn-hangzhou.aliyuncs.com/funasr_repo/funasr:funasr-runtime-sdk-online-cpu-0.1.12 \
    bash -c "nohup bash /workspace/FunASR/runtime/run_server_2pass.sh --download-model-dir /workspace/models --vad-dir damo/speech_fsmn_vad_zh-cn-16k-common-onnx --model-dir iic/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-online --online-model-dir damo/speech_paraformer-large_asr_nat-zh-cn-16k-common-vocab8404-online-onnx --punc-dir damo/punc_ct-transformer_zh-cn-common-vad_realtime-vocab272727-onnx --lm-dir damo/speech_ngram_lm_zh-cn-ai-wesp-fst --itn-dir thuduj12/fst_itn_zh --certfile 0 --hotword /workspace/models/hotwords.txt > /var/log/funasr.log 2>&1 & tail -f /var/log/funasr.log"
```

## funASR offline

```bash
# 拉取镜像
docker pull registry.cn-hangzhou.aliyuncs.com/funasr_repo/funasr:funasr-runtime-sdk-cpu-0.4.7
# 创建模型文件夹
mkdir -p /mnt/data/funasr/models
# 运行容器
# cSpell: disable-next-line
docker run -p 9096:10095 -itd -w /workspace/FunASR/runtime --privileged=true \
    --name funASR_offline --restart=always -v /mnt/data/funasr/models:/workspace/models \
    registry.cn-hangzhou.aliyuncs.com/funasr_repo/funasr:funasr-runtime-sdk-cpu-0.4.7 \
    bash -c "nohup bash /workspace/FunASR/runtime/run_server.sh --download-model-dir /workspace/models --vad-dir damo/speech_fsmn_vad_zh-cn-16k-common-onnx --model-dir damo/speech_paraformer-large-vad-punc_asr_nat-zh-cn-16k-common-vocab8404-onnx  --punc-dir damo/punc_ct-transformer_cn-en-common-vocab471067-large-onnx --lm-dir damo/speech_ngram_lm_zh-cn-ai-wesp-fst --itn-dir thuduj12/fst_itn_zh --certfile 0 --hotword /workspace/models/hotwords.txt > /var/log/funasr.log 2>&1 & tail -f /var/log/funasr.log"
```

## Cosy-voice

```bash
git clone --recursive https://github.com/FunAudioLLM/CosyVoice.git
cd CosyVoice/
cd runtime/python/
docker build -t cosy-voice .

docker run -d -p 9099:50000 --name cosy-voice --restart=always \
    -v /mnt/data/CosyVoice/pretrained_models:/models cosy-voice \
    /bin/bash -c \
    "cd /opt/CosyVoice/CosyVoice/runtime/python/fastapi && python3 server.py --port 50000 --model_dir /models/CosyVoice2-0.5B && sleep infinity"

cd fastapi && python3 client.py --port 50000 --mode <sft|zero_shot|cross_lingual|instruct>
```

## Jitsi Meet

- **nginx 反代**：`server/deploy/nginx-default` 里 `/meet/` → `127.0.0.1:18080`
- **Docker**：mini `/mnt/data/jitsi-meet`；`PUBLIC_URL` 与对外 URL 一致（含 `/meet`）
- **访问**：`https://<域名>/meet/`（无尾斜杠会 301）

### 端口（mini / docker-jitsi-meet）

| 用途 | 宿主机 | 协议 | 说明 |
| --- | --- | --- | --- |
| Web | `127.0.0.1:18080` | TCP | 本机，经 nginx 443 对外 |
| JVB 媒体 | `0.0.0.0:18000` | UDP | 须客户端可达；`JVB_PORT`、`JVB_ADVERTISE_IPS` |
| JVB REST | `127.0.0.1:8080` | TCP | 本机 |
| Jicofo | `127.0.0.1:8888` | TCP | 本机 |
| Prosody | 容器内 | TCP | 通常不映射 |

路由器放行 **UDP 18000** 到 mini（`JVB_ADVERTISE_IPS`，当前 `192.168.50.172`）。
NATAPP 仅 TCP 时外网会议可能要 TURN。

部署：Mac push → mini pull →「配置 nginx」`cp` + `reload`。

## docker-chrome

```bash
docker run \
    --name chrome-novnc --restart=always \
    -e PORT=8080 \
    -p 9103:8080 \
    -e VNC_PASS=Zhao575936 \
    -e VNC_RESOLUTION=1600x900 \
    -d vital987/chrome-novnc:latest
```

## 自签证书

```bash
sudo mkcert -cert-file /etc/ssl/self-signed/selfsigned.crt \
     -key-file /etc/ssl/self-signed/selfsigned.key \
     192.168.50.172 192.168.50.172 localhost 127.0.0.1
```

## 服务器端口

| Server         | Port     | Server           | Port  |
| -------------- | -------- | ---------------- | ----: |
| my-todo        | 8000     | funASR-online    | 9095  |
| code-server    | 8001     | funASR-offline   | 9096  |
| mysql          | 8002     | ollama           | 9097  |
| DBGate         | 8003     | dify             | 9098  |
| nginx          | 8848/443 | cosy-voice       | x9099 |
| redis          | 6379     | chml_frp         | 9100  |
| cockpit        | 9090     | stable-diffusion | 9101  |
| portainer      | 9000     | cursor-proxy     | 9102  |
| redis_insight  | 9001     | chrome           | 9103  |
| video_factory  | 9002     | mock-agent       | 9104  |
| jitsi web      | 18080    | jitsi JVB (UDP)  | 18000 |
| jitsi jvb REST | 8080     | jitsi jicofo     |  8888 |
