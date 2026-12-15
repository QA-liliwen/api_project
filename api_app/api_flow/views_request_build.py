import json
import re
import time
import requests
from api_app.models import *


def replace_user_data(user_data):
    for key in user_data.keys():
        if '#' in user_data[key]:
            pars = re.findall(r'#(.*?)#', user_data[key])
            for par in pars:
                code_par = DB_request_PAR.objects.filter(name=par)[0].code
                try:
                    value = str(eval(code_par))
                except:
                    value = str(code_par)
                user_data[key] = user_data[key].replace("#%s#" % par, value)
    print('全局变量替换后的用户变量:', user_data)
    return user_data


# 请求模块
def do_request(step, session=''):
    # step.timeout 用上
    '''
    request_sign = models.BooleanField('是否加密验签',default=False)
    request_cert = models.BooleanField('是否带证书',default=False)
    request_proxy = models.BooleanField('是否加代理',default=False)
    '''
    ####
    final_res = {"data": {}, "msg": "", "code": 0}
    ####
    res = ''
    method = step.request_method
    url = step.request_url
    headers = step.request_headers.encode('utf-8').decode('latin1')
    body = step.request_body.encode('utf-8').decode('latin1')
    body_method = step.request_body_method
    timeout = step.timeout
    # 处理header
    headers = json.loads(headers)
    headers.update({})  # 增加额外的绕过风控请求头
    # 处理url,安全过滤用
    if 'xxx.com' in url:
        final_res["code"] = -2
        final_res["msg"] = "命中安全防御！"
        return final_res
    # 实际发送请求  后续要升级的：post/get/put/delete,file,其他的请求体类型。
    if method in ['get', 'Get', 'GET']:
        if session:
            # print('需要分组',session)
            res = session.get(url, headers=headers, timeout=timeout)
        else:
            res = requests.get(url, headers, timeout=timeout)
            if res.status_code != 200:
                raise Exception('接口请求失败'+str(res.status_code))
    elif method in ['post', 'Post', 'POST']:
        # 处理请求体
        if body in ['', None, 'None', ' ']:
            body = '{}'
        # 处理请求体类型
        if body_method == 'raw_json':
            headers["Content-Type"] = 'application/json'
        elif body_method == 'form-data':
            try:
                body = json.loads(body)
            except:
                body = {}
        elif body_method == 'x-www-form-urlencoded':
            headers['Content-Type'] = 'application/x-www-form-urlencoded'
        else:  # 其他 比如none
            body = {}
        if session:
            res = session.post(url, headers=headers, data=body, timeout=timeout)
        else:
            res = requests.post(url, headers=headers, data=body, timeout=timeout)
            if res.status_code != 200:
                raise Exception('接口请求失败'+str(res.status_code))
    final_res["code"] = 0
    final_res["msg"] = "请求成功"
    final_res["data"] = res
    return final_res


def build(user_data, steps):
    # 声明最终返回值
    res = {}
    # 检查数据或打补丁
    if not user_data or steps == []:
        res["code"] = -1
        res["msg"] = '数据或步骤丢失'
        return res
    # 替换全局变量
    user_data = replace_user_data(user_data)
    # 遍历所有步骤
    for step in steps:
        print('-'*10,step.name,'-'*10)
        print('过滤id是否执行:{}, 前延迟:{}s, 后延迟:{}s, 执行次数:{}, 重试次数:{}, 最大等待时间:{}s'.format(step.ifdo, step.delay_before, step.delay_after, step.docounts, step.retry, step.timeout))
        # 执行次数
        for dc in range(int(step.docounts)):
            if step.ifdo == True:
                for retry_count in range(int(step.retry) + 1):
                    # 前延迟
                    time.sleep(int(step.delay_before))
                    try:  # 重试等
                        # 把步骤骨架steps和用户数据user_data进行融合 {# #}
                        if step.method == 'r':
                            # url 此处做了str处理，可能会引发其他错误
                            pars_url_userdata = re.findall(r'{#(.*?)#}', str(step.request_url))
                            for puu in pars_url_userdata:
                                step.request_url = step.request_url.replace('{#%s#}' % puu, str(user_data[puu]))
                            print('用户变量替换url:', step.request_url)
                            # header
                            pars_header_userdata = re.findall(r'{#(.*?)#}', str(step.request_headers))
                            for phu in pars_header_userdata:
                                step.request_headers = step.request_headers.replace('{#%s#}' % phu, str(user_data[phu]))
                            print('用户变量替换请求头:', step.request_headers)
                            # body
                            pars_body_userdata = re.findall(r'{#(.*?)#}', str(step.request_body))
                            for pbu in pars_body_userdata:
                                step.request_body = step.request_body.replace('{#%s#}' % pbu, str(user_data[pbu]))
                            print('用户变量替换请求体:', step.request_body)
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
                            pars_url_tmpdata = re.findall(r'\[#(.*?)#]', str(step.request_url))
                            for put in pars_url_tmpdata:
                                step.request_url = step.request_url.replace('[#%s#]' % put, eval(put))
                            print('临时变量替换url:', step.request_url)
                            # header
                            pars_header_tmpdata = re.findall(r'\[#(.*?)#]', str(step.request_headers))
                            for pht in pars_header_tmpdata:
                                step.request_headers = step.request_headers.replace('[#%s#]' % pht, eval(pht))
                            print('临时变量替换请求头:', step.request_headers)
                            # body
                            pars_body_tmpdata = re.findall(r'\[#(.*?)#]', str(step.request_body))
                            for pbt in pars_body_tmpdata:
                                step.request_body = step.request_body.replace('[#%s#]' % pbt, eval(pbt))
                            print('临时变量替换请求体:', step.request_body)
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
                                session_x = 'session_' + str(step.request_group)
                                try:  # 已有
                                    eval(session_x)
                                except:  # 首次创建
                                    exec("%s = requests.session()" % session_x)  # session_1 = requests.session()
                                    exec("%s.keep_alive = False" % session_x)  # session_1.keep_alive = False
                                step_res = do_request(step, session=eval(session_x))  # 传过去带session的
                            else:
                                step_res = do_request(step)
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
                            # 正则提取
                            if step.request_extract_re not in [None, '', 'None']:
                                extracts = step.request_extract_re.split('|||')
                                for ex in extracts:
                                    key = ex.split('=')[0].strip()
                                    value = ex.split('=')[1].strip()
                                    re_value = re.findall(r'%s' % value, str(step_res['data'].text))[0]
                                    exec("%s = %s" % (key, repr(re_value)))
                                    print('生成正则临时变量:', "%s = %s" % (key, repr(re_value)))
                            # 路径提取 gzh_name=./data/gzh|||gzh_id = ./data/id
                            if step.request_extract_path not in [None, '', 'None']:
                                extracts = step.request_extract_path.split('|||')
                                for ex in extracts:
                                    key = ex.split('=')[0].strip()
                                    value = ex.split('=')[1].strip()
                                    paths = value.split('/')
                                    path_value = step_res['data'].json()
                                    for ps in paths:
                                        if ps not in ['.', '', ' ']:
                                            path_value = path_value[ps]
                                    exec("%s = %s" % (key, repr(path_value)))
                                    print('生成路径临时变量:', "%s = %s" % (key, repr(path_value)))
                        # elif step.method == 's':
                        #     # 下标提取 gzh_name=0/2|||gzh_id=1/3
                        #     if step.sql_extract_index not in [None, '', 'None']:
                        #         extracts = step.sql_extract_index.split('|||')
                        #         for ex in extracts:
                        #             key = ex.split('=')[0].strip()
                        #             value = ex.split('=')[1].strip()
                        #             row = int(value.split('/')[0])
                        #             column = int(value.split('/')[1])
                        #             index_value = step_res['data'][row][column]
                        #             exec("%s = %s" % (key, repr(index_value)))
                        # elif step.method == 'l':
                        #     # 正则提取
                        #     if step.linux_extract_re not in [None, '', 'None']:
                        #         extracts = step.linux_extract_re.split('|||')
                        #         for ex in extracts:
                        #             key = ex.split('=')[0].strip()
                        #             value = ex.split('=')[1].strip()
                        #             re_value = re.findall(r'%s' % value, str(step_res['data']))[0]
                        #             exec("%s = %s" % (key, repr(re_value)))
                        # 提取变量到最终返回 名字=gzh': '(.*?)'|||ID=id': (.*?)}
                        # 正则提取
                        if step.final_res_re not in [None, '', 'None']:
                            extracts = step.final_res_re.split('|||')
                            for ex in extracts:
                                key = ex.split('=')[0].strip()
                                value = ex.split('=')[1].strip()
                                re_value = re.findall(r'%s' % value, str(step_res['data'].text))[0]
                                print('最终结果 - 变量名:{}, 表达式:{}, 获取值:{}'.format(key, value, re_value))
                                res[key] = re_value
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
