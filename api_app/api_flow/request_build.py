import json
import re
import time
import requests
import urllib3
from api_app.api_flow.request_build_helpers import (
    build_global_vars,
    inject_account_tokens,
    replace_global_vars,
    replace_user_data,
    run_extract_rules,
)

urllib3.disable_warnings()


# 请求模块
def do_request(step, url=None, headers=None, body=None, session=''):
    final_res = {"data": {}, "msg": "", "code": 0}

    method = str(step.request_method or 'GET').strip().upper()
    url = str(step.request_url if url is None else url).strip()
    headers_str = str(step.request_headers if headers is None else headers or '').strip()
    body_str = str(step.request_body if body is None else body or '')
    body_method = str(step.request_body_method or 'none').strip().lower()
    timeout = int(step.timeout or 60)

    # 1. 解析请求头（去掉原来的 latin1 乱码转码，空字符串安全兜底为空字典）
    headers_dict = json.loads(headers_str) if headers_str else {}

    # 2. 按 body_method 准备请求体（统一 UTF-8，避免中文乱码）
    data = None
    has_ct = any(k.lower() == 'content-type' for k in headers_dict)
    if body_method == 'none':
        data = None
    elif body_method == 'raw_json':
        if not has_ct:
            headers_dict['Content-Type'] = 'application/json; charset=utf-8'
        data = (body_str.strip() or '{}').encode('utf-8')
    elif body_method == 'x-www-form-urlencoded':
        if not has_ct:
            headers_dict['Content-Type'] = 'application/x-www-form-urlencoded; charset=utf-8'
        stripped = body_str.strip()
        if stripped.startswith('{') and stripped.endswith('}'):
            try:
                data = json.loads(stripped)
            except Exception:
                data = body_str.encode('utf-8')
        else:
            data = body_str.encode('utf-8')
    elif body_method == 'form-data':
        try:
            data = json.loads(body_str) if body_str.strip() else {}
        except Exception:
            data = body_str.encode('utf-8')
    else:  # raw_text 等其他纯文本类型
        data = body_str.encode('utf-8')

    # 3. 统一发包（同时支持 GET/POST/PUT/DELETE/PATCH 等，修复原 GET 漏写 headers= 的 Bug）
    req_kwargs = {
        'headers': headers_dict,
        'timeout': timeout,
        'verify': False,
    }
    if data is not None:
        req_kwargs['data'] = data

    if session:
        res = session.request(method, url, **req_kwargs)
    else:
        res = requests.request(method, url, **req_kwargs)

    # 4. 统一校验 2xx 状态码（不管是否带 session 都校验）
    if not (200 <= res.status_code < 300):
        raise Exception(f'接口请求失败: HTTP {res.status_code}')

    final_res["code"] = 0
    final_res["msg"] = "请求成功"
    final_res["data"] = res
    return final_res


def build(user_data, steps, all_inputs=None, domain_id=None, env_id=None, force_refresh_token=False):
    # 声明最终返回值
    res = {}
    # 检查步骤是否为空（允许无表单入参的工具运行）
    if not steps:
        res["code"] = -1
        res["msg"] = '步骤丢失'
        return res
    # 1. 准备全局变量（静态全局变量 + 环境只读变量 + 动态时间戳）
    try:
        global_vars, env_ctx = build_global_vars(domain_id=domain_id, env_id=env_id)
    except Exception as e:
        res["code"] = -1
        res["msg"] = f'环境/域名配置异常: {e}'
        return res
    # 2. 替换用户变量里的 #全局变量#，并为 account 控件自动换取 Token
    user_data = replace_user_data(user_data or {}, global_vars)
    token_err = inject_account_tokens(all_inputs, user_data, env_ctx, force_refresh_token=force_refresh_token)
    if token_err:
        res["code"] = -1
        res["msg"] = token_err
        return res
    # 用普通字典存放临时变量和登录态 Session（替代原来的 exec/eval）
    temp_vars = {}
    sessions = {}
    # 遍历所有步骤
    for step in steps:
        print('-'*10,step.name,'-'*10)
        print('过滤id是否执行:{}, 前延迟:{}s, 后延迟:{}s, 执行次数:{}, 重试次数:{}, 最大等待时间:{}s'.format(step.ifdo, step.delay_before, step.delay_after, step.docounts, step.retry, step.timeout))
        # 执行次数
        for dc in range(int(step.docounts)):
            # 每次循环刷新动态变量（#loop_index# 从 1 开始，#timestamp# 现算）
            global_vars['loop_index'] = str(dc + 1)
            global_vars['timestamp'] = str(int(time.time()))
            if step.ifdo == True:
                for retry_count in range(int(step.retry) + 1):
                    # 前延迟
                    time.sleep(int(step.delay_before))
                    try:  # 重试等
                        # 每次循环/重试都从 step 拷贝出局部变量来替换，不覆盖 step 本身
                        url = str(step.request_url or '')
                        headers = str(step.request_headers or '{}')
                        body = str(step.request_body or '')
                        # 把步骤骨架steps和用户数据user_data进行融合 {# #}
                        if step.method == 'r':
                            # url
                            pars_url_userdata = re.findall(r'{#(.*?)#}', url)
                            for puu in pars_url_userdata:
                                url = url.replace('{#%s#}' % puu, str(user_data[puu]))
                            print('用户变量替换url:', url)
                            # header
                            pars_header_userdata = re.findall(r'{#(.*?)#}', headers)
                            for phu in pars_header_userdata:
                                headers = headers.replace('{#%s#}' % phu, str(user_data[phu]))
                            print('用户变量替换请求头:', headers)
                            # body
                            pars_body_userdata = re.findall(r'{#(.*?)#}', body)
                            for pbu in pars_body_userdata:
                                body = body.replace('{#%s#}' % pbu, str(user_data[pbu]))
                            print('用户变量替换请求体:', body)
                        # elif step.method == 's':
                        #     # body
                        #     pars_body_userdata = re.findall(r'{#(.*?)#}', str(step.sql_body))
                        #     for pbu in pars_body_userdata:
                        #         step.sql_body = step.sql_body.replace('{#%s#}' % pbu, user_data[pbu])
                        # elif step.method == 'l':
                        #     # body
                        #     pars_body_userdata = re.findall(r'{#(.*?)#}', str(step.linux_body))
                        #     for pbu in pars_body_userdata:
                        #         step.linux_body = step.linux_body.replace('{#%s#}' % pbu, user_data[pbu])
                        else:
                            res['code'] = -998
                            res['msg'] = '步骤类型错误'
                            return res
                        # 把步骤骨架steps和动态临时变量(前面步骤提取出来的)融合  [# #]
                        if step.method == 'r':
                            # url
                            pars_url_tmpdata = re.findall(r'\[#(.*?)#]', url)
                            for put in pars_url_tmpdata:
                                url = url.replace('[#%s#]' % put, str(temp_vars[put]))
                            print('临时变量替换url:', url)
                            # header
                            pars_header_tmpdata = re.findall(r'\[#(.*?)#]', headers)
                            for pht in pars_header_tmpdata:
                                headers = headers.replace('[#%s#]' % pht, str(temp_vars[pht]))
                            print('临时变量替换请求头:', headers)
                            # body
                            pars_body_tmpdata = re.findall(r'\[#(.*?)#]', body)
                            for pbt in pars_body_tmpdata:
                                body = body.replace('[#%s#]' % pbt, str(temp_vars[pbt]))
                            print('临时变量替换请求体:', body)
                            # 替换步骤里的 #全局变量#（如 #domain#、#env#、#timestamp#、#loop_index#）
                            url = replace_global_vars(url, global_vars)
                            headers = replace_global_vars(headers, global_vars)
                            body = replace_global_vars(body, global_vars)
                        # elif step.method == 's':
                        #     # body
                        #     pars_body_tmpdata = re.findall(r'[#(.*?)#]', str(step.sql_body))
                        #     for pbt in pars_body_tmpdata:
                        #         step.sql_body = step.sql_body.replace('[#%s#]' % pbt, eval(pbt))
                        # elif step.method == 'l':
                        #     # body
                        #     pars_body_tmpdata = re.findall(r'[#(.*?)#]', str(step.linux_body))
                        #     for pbt in pars_body_tmpdata:
                        #         step.linux_body = step.linux_body.replace('[#%s#]' % pbt, eval(pbt))
                        # 调用组件执行步骤
                        if step.method == 'r':
                            if step.request_group not in ['', ' ', None, 0]:  # 检查数据库登录态分组字段是否不为空
                                group_id = step.request_group
                                if group_id not in sessions:
                                    sessions[group_id] = requests.session()
                                    sessions[group_id].keep_alive = False
                                step_res = do_request(step, url=url, headers=headers, body=body, session=sessions[group_id])  # 传过去带session的
                            else:
                                step_res = do_request(step, url=url, headers=headers, body=body)
                        # elif step.method == 's':
                        #     step_res = do_sql(step)
                        # elif steps.method == 'l':
                        #     step_res = do_linux(step)
                        # 判断步骤执行结果是否成功
                        if step_res['code'] != 0:
                            res["code"] = step_res['code']
                            res["msg"] = step_res['msg']
                            return res

                        # 断言结果
                        if step.method == 'r':
                            if step.request_assert_str in [None, '', 'None'] or step.request_assert_str in str(
                                    step_res['data'].text):
                                print('返回结果断言成功')
                            else:
                                print('返回结果断言失败')
                                raise Exception('断言失败')
                        # elif step.method == 's':
                        #     if step.sql_assert_str in [None, '', 'None'] or step.sql_assert_str in str(
                        #             step_res['data']):
                        #         pass
                        #     else:
                        #         raise Exception('断言失败')
                        # elif step.method == 'l':
                        #     if step.linux_assert_str in [None, '', 'None'] or step.linux_assert_str in str(
                        #             step_res['data']):
                        #         pass
                        #     else:
                        #         raise Exception('断言失败')
                        # 提取变量持久化
                        print('接口响应结果:', step_res)
                        print('接口响应体:', step_res['data'].text)
                        if step.method == 'r':
                            # 步骤临时变量提取（写入 temp_vars，供后续步骤 [#变量#] 使用）
                            if step.extract_rules:
                                extracted = run_extract_rules(step.extract_rules, step_res['data'])
                                temp_vars.update(extracted)
                                print('生成临时变量:', extracted)
                            # 最终结果提取（写入 res，作为最终业务产出返回）
                            if step.final_extract_rules:
                                final_extracted = run_extract_rules(step.final_extract_rules, step_res['data'])
                                res.update(final_extracted)
                                print('最终结果提取:', final_extracted)
                        # 后延迟
                        time.sleep(int(step.delay_after))
                    except Exception as e:
                        import traceback
                        res['ErrorMsg'] = str(traceback.format_exc())
                        continue
                    # 打破重试循环
                    break
                else:
                    res["code"] = -999
                    res["msg"] = '构造失败:' + step.name
                    return res
    # 返回最终结果
    res["code"] = 0
    res["msg"] = '构造成功'
    return res
