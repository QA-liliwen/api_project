import json
import os
import re
import json_tools
import pinyin
from django.http import HttpResponse, HttpResponseRedirect, FileResponse
from django.shortcuts import render
from django.views.decorators.clickjacking import xframe_options_sameorigin
from api_app.models import *
from api_app.api_flow.views_request_build import build


# 修改全局变量，用于测试
def change_par(request):
    name = request.POST['name']
    code = request.POST['code']
    if not DB_request_PAR.objects.filter(name=name).exists():
        DB_request_PAR.objects.create(name=name, code=code)
    else:
        old_code = list(DB_request_PAR.objects.filter(name=name).values())[0]['code']
        if old_code in ['', ' ', None]:
            new_code=code
            DB_request_PAR.objects.filter(name=name).update(code=code)
        else:
            new_code = old_code + '-' + code
            DB_request_PAR.objects.filter(name=name).update(code=new_code)
    res = {'name': name, 'code': new_code}
    return HttpResponse(json.dumps(res), content_type='application/json')


# 接口工具首页
def request_tools(request):
    first_tags = DB_FirstTag.objects.filter(is_del=False).order_by('sort', 'id')
    res = {'tools': DB_request_tools.objects.filter(), 'first_tags': first_tags}
    return render(request, 'api_flow/request_tools.html', res)


# 新建工具
def save_tools(request):
    name = request.GET['tools_name']
    des = request.GET['tools_des']
    DB_request_tools.objects.create(name=name, des=des)
    return HttpResponse('')


# 删除工具
def del_tools(request, id):
    DB_request_tools.objects.filter(id=id).delete()
    return HttpResponseRedirect('/request_tools/')
    # return home(request)


# 进入运行工具页
@xframe_options_sameorigin
def run_tools(request, id):
    res = {'tool': list(DB_request_tools.objects.filter(id=id).values())[0]}
    # print(res['tool']['all_inputs'])
    res['all_inputs'] = json.dumps(eval(res['tool']['all_inputs']))
    return render(request, 'api_flow/run_tools.html', res)


# 进入编辑工具页
def set_tools(request, id):
    first_tags = DB_FirstTag.objects.filter(is_del=False).order_by('sort', 'id')
    res = {'tool': list(DB_request_tools.objects.filter(id=id).values())[0],
           'request_steps': DB_request_steps.objects.filter(tool_id=id).order_by('order'),
           'first_tags': first_tags}
    return render(request, 'api_flow/set_tools.html', res)


# 保存工具标题和描述
def request_tools_save_NameAndDes(request):
    tool_id = request.GET['tool_id']
    tool_name = request.GET['tool_name']
    tool_des = request.GET['tool_des']
    DB_request_tools.objects.filter(id=tool_id).update(name=tool_name, des=tool_des)
    return HttpResponse('')


# 增加一个输入all_inputs
def request_tools_add_input(request):
    tool_id = request.GET['tool_id']
    which = request.GET['which']
    tools = DB_request_tools.objects.filter(id=tool_id)
    all_inputs = tools[0].all_inputs  # 获取旧的all_inputs
    # 整合all_inputs
    # 字符串 输入类型text, des: 属性描述, need_user: 高亮, default_value: 展示默认值, help_text: 输入帮助, par_name: 前端id,用户变量名
    # 单选框 输入类型radio, des: 属性描述, data{des: 选项, value: 选项值, chose: 默认选中, filter_id: 过滤id }, par_name: 前端id,用户变量名
    # 多选下拉 输入类型which, des: 属性描述, data{des: 选项, value: 选项值, chose: 默认选中}, par_name: 前端id,用户变量名

    if which == 'text':
        new_input = {"type": which, "des": "-", "need_user": True, "default_value": "", "help_text": "请在此输入...", "par_name": ""}
    elif which == 'radio':
        new_input = {"type": which, "des": "-", "data": [{"des": "", "value": "", "chose": True, "filter_id": ""},
                                                         {"des": "", "value": "", "chose": True, "filter_id": ""}], "par_name": ""}
    else:
        new_input = {"type": which, "des": "-", "data": [{"des": "", "value": "", "chose": False}, {"des": "", "value": "", "chose": False}], "par_name": ""}
    all_inputs = eval(all_inputs)
    all_inputs.append(new_input)
    all_inputs = str(all_inputs)
    tools.update(all_inputs=all_inputs)  # 更新all_inputs
    return HttpResponse('')


# 获取输入all_inputs
def get_request_tools_all_inputs(request):
    tool_id = request.GET['tool_id']
    all_inputs = DB_request_tools.objects.filter(id=tool_id)[0].all_inputs
    res = {"all_inputs": eval(all_inputs)}
    return HttpResponse(json.dumps(res), content_type='application/json')


# 保存输入all_inputs
def request_tools_save_input(request):
    tool_id = request.GET['tool_id']
    input_index = request.GET['input_index']
    s2_input = request.GET['s2_input']
    tool = DB_request_tools.objects.filter(id=tool_id)[0]
    all_inputs = tool.all_inputs
    all_inputs = eval(all_inputs)
    tmp_input = json.loads(s2_input)
    if not tmp_input['par_name']:
        tmp_input['par_name'] = pinyin.get_initial(tmp_input['des']).replace(' ', '')
        # 检查重名
        for i in all_inputs:
            if i['par_name'] == tmp_input['par_name']:
                tmp_input['par_name'] += '_2'
    all_inputs[int(input_index)] = tmp_input
    all_inputs = str(all_inputs)
    tool.all_inputs = all_inputs
    tool.save()
    return HttpResponse('')


# 删除输入all_inputs
def request_tools_del_input(request):
    tool_id = request.GET['tool_id']
    input_index = request.GET['input_index']
    tool = DB_request_tools.objects.filter(id=tool_id)[0]
    all_inputs = tool.all_inputs
    all_inputs = eval(all_inputs)  # 变成列表嵌套字典
    del all_inputs[int(input_index)]
    all_inputs = str(all_inputs)
    tool.all_inputs = all_inputs
    tool.save()
    return HttpResponse('')


# 获取步骤数据
def request_tools_get_step(request):
    step_id = request.GET['step_id']
    data = DB_request_steps.objects.filter(id=step_id).values()[0]
    res = {'res': data}
    return HttpResponse(json.dumps(res), content_type='application/json')


# 新增步骤数据
def request_tools_add_step(request, tid):
    count = len(DB_request_steps.objects.filter(tool_id=tid))
    DB_request_steps.objects.create(tool_id=tid, order=(count + 1) * 10, name='新步骤')
    return HttpResponseRedirect('/set_tools/%s/' % tid)


# 保存步骤数据
def request_tools_save_step(request, sid):
    tool_id = DB_request_steps.objects.filter(id=sid)[0].tool_id
    step_data = request.POST.dict()
    # print(step_data)
    # 进行checkbox的处理，如果传参为false，form表单可能传回的字典中直接不展示这个属性。所以全部重新赋值为false
    for i in ['ifdo', 'request_cert', 'request_proxy', 'request_sign']:
        if not step_data.get(i, False):
            step_data[i] = False
        else:
            step_data[i] = True
    DB_request_steps.objects.filter(id=sid).update(**step_data)
    return HttpResponseRedirect('/set_tools/{}/'.format(tool_id))


# 删除步骤
def request_tools_del_step(request, sid):
    step = DB_request_steps.objects.filter(id=sid)
    tool_id = step[0].tool_id
    step.delete()
    return HttpResponseRedirect('/set_tools/' + tool_id + '/')


# 进入数据工具页
@xframe_options_sameorigin
def set_tools_test(request, id):
    # print(id)
    tool = list(DB_request_tools.objects.filter(id=id).values())[0]
    res = {'tool': tool}
    return render(request, 'api_flow/set_tools_test.html', res)


# 数据工具页 - 获取日志
def request_tools_get_log(request):
    tool_id = request.GET['tool_id']
    log = DB_request_tools.objects.filter(id=tool_id)[0].log
    res = '【日志】上次执行详细信息如下：\n' + log
    return HttpResponse(res)


# 数据工具页 - 删除日志
def request_tools_del_log(request, tid):
    DB_request_tools.objects.filter(id=tid).update(log='')
    return HttpResponseRedirect('/set_tools/' + tid + '/')


# 数据工具页 - 获取步骤可用变量
def request_tools_get_variable_log(request):
    res = {}
    step_id = request.GET['step_id']
    step = DB_request_steps.objects.filter(id=step_id)[0]
    tool_id = step.tool_id
    tool = DB_request_tools.objects.filter(id=tool_id)[0]
    # 新建res
    res = '【变量】目前可用变量名如下：\n------------全局变量以# #获取------------\n/admin/api_app/db_request_par/\n\n------------用户变量以{# #}获取------------\n'
    # 拿到工具下的用户变量
    all_inputs = eval(tool.all_inputs)
    for i in all_inputs:
        res += i['des'] + ' : ' + i['par_name'] + '\n'
    # 拿到此步骤执行顺序之前的步骤所产生的临时变量名
    res += '\n------------临时变量以[# #]获取------------\n'
    now_order = step.order
    before_steps = DB_request_steps.objects.filter(order__lt=now_order)
    for i in before_steps:
        res += i.name + '：\n'
        request_extract_re = i.request_extract_re
        if request_extract_re:
            res += '  '.join([e.split('=')[0].rstrip() for e in request_extract_re.split('|||')]) + '  '
        request_extract_path = i.request_extract_path
        if request_extract_path:
            res += '  '.join([e.split('=')[0].rstrip() for e in request_extract_path.split('|||')]) + '\n'
    return HttpResponse(res)


# 数据工具页 - 运行正则检查工具
def tool_recheck_play(request):
    tool_recheck_expression = request.GET['tool_recheck_expression']
    tool_recheck_old = request.GET['tool_recheck_old']
    res = re.findall(tool_recheck_expression, tool_recheck_old)
    # print(res)
    return HttpResponse(str(res))


# 数据工具页 - diff_json工具
def tool_diff_play(request):
    try:
        tool_diff_old = json.loads(request.GET['tool_diff_old'])
        tool_diff_new = json.loads(request.GET['tool_diff_new'])
    except Exception as e:
        return HttpResponse('输入不符合json规范，异常字符位置：' + str(e))
    res = json_tools.diff(tool_diff_old, tool_diff_new)
    # print(res)
    return HttpResponse(res)


# 筛选自定义步骤
def get_steps(tool_id, user_data):
    all_steps = DB_request_steps.objects.filter(tool_id=tool_id).order_by('order')
    all_inputs = eval(DB_request_tools.objects.filter(id=tool_id)[0].all_inputs)
    del_filter = []
    for ai in all_inputs:
        # 遍历all_inputs的所有数据
        if ai['type'] in ['radio']:
            # 如果为单选框类型，则再次遍历单选选项
            for d in ai['data']:
                if d['filter_id'] not in ['', None, ' ', False]:
                    # 如果定义的过滤id被设置了，则提取其数据
                    par_name = ai['par_name']
                    par_value = d['value']
                    if user_data[par_name] == par_value:  # 说明过滤规则中了
                        del_filter.append(d['filter_id'])
    res_steps = []
    # 添加正常步骤进去
    for i in all_steps:
        if i.filter_id not in del_filter:
            res_steps.append(i)
    return res_steps  # 应该是一个列表


# 执行脚本
def tools_run(request):
    tool_id = request.GET['tool_id']
    user_data = json.loads(request.GET['user_data'])
    # 获取步骤
    steps = get_steps(tool_id, user_data)
    # 真实构造
    print('用户变量:', user_data)
    print('接口步骤:', steps)
    res = build(user_data, steps)
    DB_request_tools.objects.filter(id=tool_id).update(log=res)
    return HttpResponse(json.dumps(res), content_type='application/json')


# 教程
def request_help(request):
    doc_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'templates', 'api_flow', 'DataFactory.docx')
    file = open(doc_path, 'rb')
    response = FileResponse(file)
    response['Content-Type'] = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    response['Content-Disposition'] = 'attachment;filename= ' + '数据工厂创建教程'.encode('utf-8').decode('ISO-8859-1') + '.docx'
    return response

