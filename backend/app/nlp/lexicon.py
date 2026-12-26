# -*- coding: utf-8 -*-
"""领域词典与关系规则资源。

系统中所有"知识"集中在本文件：
* ENTITY_TYPES —— 实体类型定义（中文名、配色、排序）
* ORG / LOC / PERSON / PRODUCT 词典
* RELATION_RULES —— 关系模板（触发词 + 头尾类型约束）
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Sequence

# --------------------------------------------------------------------------- #
# 实体类型
# --------------------------------------------------------------------------- #

ENTITY_TYPES: dict[str, dict] = {
    "PERSON": {"label": "人物", "color": "#6366f1", "short": "人"},
    "ORG": {"label": "组织机构", "color": "#0ea5e9", "short": "机"},
    "LOC": {"label": "地理位置", "color": "#10b981", "short": "地"},
    "TIME": {"label": "时间", "color": "#f59e0b", "short": "时"},
    "MONEY": {"label": "金额", "color": "#8b5cf6", "short": "额"},
    "PRODUCT": {"label": "产品技术", "color": "#f43f5e", "short": "品"},
    "CONCEPT": {"label": "概念", "color": "#64748b", "short": "概"},
    "ATTR": {"label": "属性", "color": "#0d9488", "short": "性"},
}

ENTITY_TYPE_ORDER = ["PERSON", "ORG", "LOC", "TIME", "MONEY", "PRODUCT", "CONCEPT", "ATTR"]


# --------------------------------------------------------------------------- #
# 词典
# --------------------------------------------------------------------------- #

PERSON_SURNAMES = set(
    "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜戚谢邹喻柏水窦章云苏潘葛奚范彭郎鲁韦昌马苗凤花方俞任袁柳鲍史唐费廉岑薛雷贺倪汤滕殷罗毕郝邬安常乐于时傅皮卞齐康伍余元卜顾孟平黄和穆萧尹姚邵湛汪祁毛禹狄米贝明臧计伏成戴谈宋茅庞熊纪舒屈项祝董梁杜阮蓝闵席季麻强贾路娄危江童颜郭梅盛林刁钟徐邱骆高夏蔡田樊胡凌霍虞万支柯昝管卢莫经房裘缪干解应宗丁宣贲邓郁单杭洪包诸左石崔吉钮龚程嵇邢滑裴陆荣翁荀羊於惠甄曲家封芮羿储靳汲邴糜松井段富巫乌焦巴弓牧隗山谷车侯宓蓬全郗班仰秋仲伊宫宁仇栾暴甘钭厉戎祖武符刘景詹束龙叶幸司韶郜黎蓟薄印宿白怀蒲邰从鄂索咸籍赖卓蔺屠蒙池乔阴郁胥能苍双闻莘党翟谭贡劳逄姬申扶堵冉宰郦雍却璩桑桂濮牛寿通边扈燕冀郏浦尚农温别庄晏柴瞿阎充慕连茹习宦艾鱼容向古易慎戈廖庾终暨居衡步都耿满弘匡国文寇广禄阙东欧殳沃利蔚越夔隆师巩厍聂晁勾敖融冷訾辛阚那简饶空曾毋沙乜养鞠须丰巢关蒯相查后荆红游竺权逯盖益桓公"
)

# 复姓（长词优先匹配）
COMPOUND_SURNAMES = [
    "欧阳", "太史", "端木", "上官", "司马", "东方", "独孤", "南宫", "万俟",
    "闻人", "夏侯", "诸葛", "尉迟", "公羊", "赫连", "澹台", "皇甫", "宗政",
    "濮阳", "公冶", "太叔", "申屠", "公孙", "慕容", "仲孙", "钟离", "长孙",
    "宇文", "司徒", "鲜于", "司空", "闾丘", "子车", "亓官", "司寇", "巫马",
    "公西", "颛孙", "壤驷", "漆雕", "乐正", "宰父", "谷梁", "拓跋", "夹谷",
    "轩辕", "令狐", "段干", "百里", "呼延", "东郭", "南门", "羊舌", "微生",
    "梁丘", "左丘", "东门", "西门", "第五",
]

# 常见人名（提高高频新闻人物的召回率）
PERSON_GAZETTEER = [
    "马云", "马化腾", "李彦宏", "雷军", "刘强东", "王兴", "黄峥", "张一鸣",
    "任正非", "董明珠", "曹德旺", "王传福", "曾毓群", "张勇", "程维",
    "梁建章", "丁磊", "周鸿祎", "罗永浩", "余承东", "蔡崇信", "孙正义",
    "马斯克", "库克", "比尔·盖茨", "扎克伯格", "黄仁勋", "李书福", "魏建军",
    "陈天石", "汤晓鸥", "李飞飞", "姚期智", "钟南山", "张文宏", "李开复",
    "沈南鹏", "张磊", "段永平", "巴菲特", "贝索斯", "纳德拉", "奥特曼",
    "梁文锋", "胡厚崑", "徐直军", "孟晚舟", "王健林", "许家印", "杨元庆",
    "柳传志", "宗庆后", "钟睒睒", "李宁", "张小龙", "张旭豪", "王小川",
    "孙飘扬",
    "陈欧", "汪滔", "李斌", "何小鹏", "李想", "王石", "郁亮", "孙宏斌",
    "王石", "马明哲", "陈东升", "郭广昌", "史玉柱", "张朝阳", "王小川",
    "任泽平", "吴晓波", "罗振宇", "董卿", "白岩松", "撒贝宁", "姚明",
    "郎平", "刘国梁", "谷爱凌", "苏炳添", "巩立姣", "武大靖", "全红婵",
    "埃隆·马斯克", "蒂姆·库克", "杰夫·贝索斯", "马克·扎克伯格",
    "萨提亚·纳德拉", "山姆·奥特曼", "唐纳德·特朗普", "乔·拜登",
    "弗拉基米尔·普京", "安格拉·默克尔", "埃马纽埃尔·马克龙",
]

ORG_GAZETTEER = [
    # 中国互联网 / 科技
    "阿里巴巴集团", "阿里巴巴", "蚂蚁集团", "支付宝", "淘宝", "天猫", "阿里云",
    "腾讯控股", "腾讯", "微信", "百度", "字节跳动", "抖音", "今日头条", "飞书",
    "华为技术有限公司", "华为", "小米科技", "小米集团", "小米", "京东集团",
    "京东", "美团点评", "美团", "大众点评", "拼多多", "网易", "滴滴出行",
    "快手", "哔哩哔哩", "知乎", "微博", "新浪", "搜狐", "携程", "去哪儿",
    "贝壳找房", "贝壳", "58同城", "三六零", "奇虎360", "搜狐公司",
    "搜狗公司", "搜狗", "饿了么", "饿了么公司", "口碑网", "盒马鲜生",
    "菜鸟网络", "蚂蚁金服", "京东物流", "中国邮政", "顺丰控股",
    "平安集团", "中国平安保险", "招商局集团", "国家开发银行",
    "商汤科技", "旷视科技", "云从科技", "依图科技", "科大讯飞", "寒武纪",
    "大疆创新", "大疆", "海康威视", "大华股份", "中兴通讯", "联想集团",
    "联想", "浪潮信息", "用友网络", "金蝶软件", "金山软件", "金山办公",
    "比亚迪股份有限公司", "比亚迪", "宁德时代", "隆基绿能", "通威股份",
    "蔚来汽车", "蔚来", "小鹏汽车", "小鹏", "理想汽车", "零跑汽车",
    "吉利汽车", "长城汽车", "上汽集团", "广汽集团", "一汽集团", "东风汽车",
    "长安汽车", "奇瑞汽车", "赛力斯", "江淮汽车",
    "中国移动", "中国电信", "中国联通", "中国广电", "国家电网", "南方电网",
    "中石油", "中国石油", "中石化", "中国石化", "中海油", "中国海油",
    "工商银行", "中国工商银行", "建设银行", "中国建设银行", "农业银行",
    "中国农业银行", "中国银行", "招商银行", "交通银行", "邮储银行",
    "中国人寿", "中国平安", "平安保险", "泰康保险", "中信集团", "中信证券",
    "华润集团", "中粮集团", "保利集团", "万科企业", "万科", "碧桂园",
    "恒大集团", "恒大", "融创中国", "龙湖集团", "保利发展",
    "京东方", "中芯国际", "华虹半导体", "紫光集团", "长江存储",
    "海尔智家", "海尔", "格力电器", "格力", "美的集团", "美的", "TCL科技",
    "三一重工", "徐工机械", "中国中车", "中国铁建", "中国中铁", "中国建筑",
    "顺丰速运", "顺丰", "中通快递", "圆通速递", "申通快递", "韵达股份",
    "海底捞", "农夫山泉", "伊利集团", "蒙牛乳业", "贵州茅台", "五粮液",
    "青岛啤酒", "安踏体育", "李宁公司", "特步", "海澜之家",
    "瑞幸咖啡", "瑞幸",
    # 国际企业
    "苹果公司", "苹果", "微软公司", "微软", "谷歌", "Alphabet", "亚马逊",
    "Meta", "特斯拉", "英伟达", "英特尔", "AMD", "高通", "台积电",
    "三星电子", "三星", "索尼", "松下", "丰田汽车", "丰田", "本田",
    "大众汽车", "宝马", "奔驰", "戴姆勒", "福特汽车", "通用汽车",
    "波音公司", "波音", "空客", "空中客车", "西门子", "飞利浦", "诺基亚",
    "爱立信", "IBM", "甲骨文", "思科", "戴尔", "惠普", "奈飞", "迪士尼",
    "沃尔玛", "麦当劳", "星巴克", "可口可乐", "百事可乐", "宝洁", "联合利华",
    "摩根大通", "高盛集团", "高盛", "摩根士丹利", "软银集团", "软银",
    "红杉资本", "贝莱德", "伯克希尔·哈撒韦", "OpenAI", "DeepSeek", "Anthropic",
    "SpaceX", "宝马集团", "大众集团", "辉瑞", "诺华", "罗氏",
    # 医药
    "恒瑞医药", "默克集团", "默克", "百济神州", "信达生物", "药明康德",
    # 机构 / 组织
    "国务院", "国家发展改革委", "发改委", "工业和信息化部", "工信部",
    "商务部", "财政部", "教育部", "科技部", "外交部", "公安部", "司法部",
    "自然资源部", "生态环境部", "交通运输部", "农业农村部", "文化和旅游部",
    "国家卫生健康委", "国家卫健委", "应急管理部", "中国人民银行", "央行",
    "中国证监会", "证监会", "国家金融监督管理总局", "国家统计局",
    "国家市场监督管理总局", "市场监管总局", "国家网信办", "网信办",
    "最高人民法院", "最高人民检察院", "国家能源局", "国家数据局",
    "新华社", "人民日报", "中央电视台", "央视", "澎湃新闻", "财新传媒",
    "第一财经", "经济观察报", "中国证券报", "上海证券报", "21世纪经济报道",
    "联合国", "世界银行", "国际货币基金组织", "世界贸易组织", "世贸组织",
    "世界卫生组织", "欧盟委员会", "欧盟", "东盟", "二十国集团", "G20",
    "亚太经合组织", "博鳌亚洲论坛", "世界经济论坛", "国际奥委会",
    "中国科学院", "中国工程院", "中国社会科学院", "中国信息通信研究院",
    "中国汽车工业协会", "中国互联网协会", "中国银行业协会",
    # 高校 / 医院
    "清华大学", "北京大学", "浙江大学", "复旦大学", "上海交通大学",
    "中国科学技术大学", "南京大学", "武汉大学", "中山大学", "华中科技大学",
    "西安交通大学", "哈尔滨工业大学", "同济大学", "中国人民大学",
    "北京航空航天大学", "北京师范大学", "南开大学", "天津大学", "厦门大学",
    "山东大学", "四川大学", "吉林大学", "中南大学", "东南大学", "湖南大学",
    "华南理工大学", "电子科技大学", "西北工业大学", "大连理工大学",
    "香港大学", "香港中文大学", "香港科技大学", "澳门大学", "台湾大学",
    "麻省理工学院", "斯坦福大学", "哈佛大学", "耶鲁大学", "普林斯顿大学",
    "加州大学伯克利分校", "牛津大学", "剑桥大学", "帝国理工学院",
    "东京大学", "首尔大学", "新加坡国立大学",
    "北京协和医院", "协和医院", "华西医院", "解放军总医院", "瑞金医院",
]

LOC_GAZETTEER = [
    # 国家
    "中国", "美国", "日本", "德国", "英国", "法国", "韩国", "印度", "俄罗斯",
    "新加坡", "加拿大", "澳大利亚", "巴西", "意大利", "西班牙", "荷兰",
    "瑞士", "瑞典", "以色列", "阿联酋", "沙特阿拉伯", "沙特", "越南", "泰国",
    "马来西亚", "印度尼西亚", "印尼", "墨西哥", "南非", "土耳其", "波兰",
    "爱尔兰", "芬兰", "丹麦", "挪威", "比利时", "奥地利", "新西兰",
    "阿根廷", "智利", "埃及", "尼日利亚", "乌克兰", "葡萄牙", "希腊",
    "捷克", "匈牙利", "罗马尼亚", "菲律宾", "巴基斯坦", "孟加拉国",
    "哈萨克斯坦", "伊朗", "伊拉克", "卡塔尔", "科威特", "哥伦比亚", "秘鲁",
    # 中国省级行政区
    "北京", "天津", "河北", "山西", "内蒙古", "辽宁", "吉林", "黑龙江",
    "上海", "江苏", "浙江", "安徽", "福建", "江西", "山东", "河南",
    "湖北", "湖南", "广东", "广西", "海南", "重庆", "四川", "贵州",
    "云南", "西藏", "陕西", "甘肃", "青海", "宁夏", "新疆", "台湾",
    "香港", "澳门", "粤港澳大湾区", "长三角", "京津冀", "珠三角",
    # 城市
    "广州", "深圳", "杭州", "南京", "苏州", "成都", "武汉", "西安",
    "长沙", "郑州", "青岛", "宁波", "厦门", "福州", "合肥", "济南",
    "沈阳", "大连", "哈尔滨", "长春", "石家庄", "太原", "兰州", "银川",
    "西宁", "乌鲁木齐", "呼和浩特", "拉萨", "昆明", "贵阳", "南宁",
    "海口", "南昌", "无锡", "佛山", "东莞", "珠海", "温州", "嘉兴",
    "连云港", "江苏连云港",
    "绍兴", "常州", "徐州", "烟台", "潍坊", "洛阳", "泉州", "南通",
    "扬州", "台州", "金华", "中山", "惠州", "汕头", "湛江", "三亚",
    "桂林", "遵义", "绵阳", "宜宾", "雄安新区", "雄安", "苏州工业园区",
    "丽江", "大理", "张家界", "西双版纳",
    "深圳龙岗区", "深圳南山区", "上海浦东新区", "浦东新区", "浦东",
    "北京海淀区", "海淀区", "朝阳区", "中关村", "临港新片区", "深圳湾",
    # 海外地名
    "硅谷", "华尔街", "曼哈顿", "伦敦", "纽约", "巴黎", "柏林", "东京",
    "首尔", "孟买", "班加罗尔", "迪拜", "莫斯科", "悉尼", "多伦多",
    "洛杉矶", "旧金山", "西雅图", "波士顿", "芝加哥", "慕尼黑",
    "奥斯汀", "得克萨斯州", "加利福尼亚州", "欧洲", "亚洲", "北美",
    "东南亚", "中东", "非洲", "拉美", "南美", "北欧", "东亚", "南亚",
]

PRODUCT_GAZETTEER = [
    "鸿蒙", "HarmonyOS", "麒麟芯片", "达摩院", "阿里云", "腾讯云", "华为云",
    "百度智能云", "文心一言", "通义千问", "豆包", "混元", "星火大模型",
    "ChatGPT", "GPT-4", "GPT-5", "Sora", "Claude", "Gemini", "Llama",
    "DeepSeek-V3", "DeepSeek-R1", "iPhone", "iPad", "MacBook", "Vision Pro",
    "Windows", "Android", "iOS", "特斯拉Model 3", "特斯拉Model Y", "Model 3",
    "Model Y", "刀片电池", "麒麟电池", "磷酸铁锂电池", "三元锂电池",
    "5G", "6G", "自动驾驶", "大模型", "云计算", "区块链",
]

# 组织后缀（正则）
ORG_SUFFIX_RE = (
    r"(?:股份有限公司|有限责任公司|有限公司|集团公司|集团|控股|公司|银行|"
    r"证券|保险|基金|信托|大学|学院|研究院|研究所|科学院|医院|疾控中心|"
    r"博物院|博物馆|图书馆|美术馆|档案馆|剧院|乐团|"
    r"管理局|监督局|委员会|协会|学会|联合会|基金会|事务所|实验室|"
    r"电视台|广播电台|日报|晚报|商报|时报|通讯社|出版社|交易所|"
    r"汽车|科技|资本|投资|地产|置业|药业|电气|重工|航空|航天|能源|"
    r"钢铁|水泥|化工|电力|传媒|影视|文化|体育|物流|快递|超市|商城)"
)

# 地点后缀（正则）
LOC_SUFFIX_RE = r"(?:特别行政区|自治区|自治州|省|市|县|镇|乡|区)"

# 触发词前后需要剔除的噪声字
EDGE_NOISE_PREFIX = "了的地在和与将已被由对为等有是并又也都还称说表示宣布日年月号从向把给让使该本这那其各自"
EDGE_NOISE_SUFFIX = "的了等及和与们中上下将等"

# 机构名左侧的关系词。jieba 会把「隶属于中国科学院」整段当成名词短语，
# 不剥掉前缀就会把「隶属于」一起算进机构名，进而让「中国科学院」消失。
# 只剥这些有成句语义的前缀，不做通用触发词剥离，避免误伤「控股集团」这类名字。
ORG_LEFT_RELATION_PREFIXES = (
    "隶属于", "直属于", "归属于", "属于", "下属", "旗下", "归于", "归入",
    "并入", "源于", "源自", "脱胎于", "包括", "以及",
)

# 角色称谓（用于 "组织 + 角色 + 人物" 结构）
ROLE_WORDS = [
    "轮值董事长", "常务董事", "董事长", "副董事长", "董事局主席", "董事会主席",
    "首席执行官", "首席技术官", "首席财务官", "首席运营官", "首席科学家",
    "创始人", "联合创始人", "总裁", "副总裁", "董事长兼CEO", "CEO", "CTO",
    "CFO", "COO", "总经理", "副总经理", "大中华区总裁", "中国区总裁",
    "法定代表人", "负责人", "发言人", "首席代表", "主席", "院长", "校长",
    "所长", "行长", "理事长", "秘书长", "总编辑", "社长",
]

# 角色词 -> 关系
ROLE_RELATION = {
    "创始人": "found",
    "联合创始人": "found",
    "首席执行官": "employ",
    "首席技术官": "employ",
    "首席财务官": "employ",
    "首席运营官": "employ",
    "首席科学家": "employ",
}


# --------------------------------------------------------------------------- #
# 指代消解资源
# --------------------------------------------------------------------------- #

# "双方 / 两者"：回指最近提到的两个实体，按提及顺序组成实体对
COREF_GROUP_WORDS = ["两家公司", "双方", "两者", "两方", "三方", "各方"]

# "后者 / 前者"：回指最近实体对中的第二个 / 第一个
COREF_LATER_WORDS = ["后者"]
COREF_EARLIER_WORDS = ["前者"]

# "该公司 / 该工厂"：回指当前语篇的主事主体（上一句的主语实体）
COREF_DEFINITE_WORDS = [
    "这家公司", "这家企业", "这家工厂", "该公司", "该集团", "该企业",
    "该工厂", "该机构", "该平台", "该银行", "该医院", "该大学",
]

# "此举 / 该交易"：事件回指，指向上一句的主事主体
COREF_EVENT_WORDS = [
    "此次收购", "本次收购", "此次交易", "本次交易", "这笔交易", "该笔交易",
    "此次合作", "本次合作", "此次投资", "本次投资", "这一举措", "该举措",
    "此举", "该交易", "这一交易",
]

# 触发词容错：允许夹在触发词中间的副词 / 时间词。
# 刻意不包含否定词（未 / 没 / 不 / 尚未），避免把否定句误判为肯定关系。
TRIGGER_FILLERS = [
    "进一步", "继续", "仍然", "依然", "已经", "曾经", "正在", "将要",
    "正式", "成功", "共同", "一度", "首次", "全面", "日前", "近日",
    "长期", "持续", "陆续", "分别", "先后", "目前", "当前", "现在",
    "仍", "已", "曾", "正", "将", "也", "还", "又", "再", "均", "都",
]


# --------------------------------------------------------------------------- #
# 关系规则
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class RelationRule:
    key: str
    label: str
    color: str
    head_types: Sequence[str]
    tail_types: Sequence[str]
    triggers: Sequence[str]
    description: str = ""
    symmetric: bool = False
    window: int = 22
    forward_pair: bool = False  # 允许 "总部位于杭州的阿里巴巴" 结构
    # 论元缺实体的开放关系（喜好 / 居住 / 创作）允许按上下文回填未登录词；
    # 财经类关系有词典、后缀与上下文线索覆盖，不回填以免把普通名词当实体。
    backfill: bool = False

    def accepts(self, head_type: str, tail_type: str) -> bool:
        return head_type in self.head_types and tail_type in self.tail_types


# 亲属称谓是封闭小词表（人名/物名才是开放集合）：句子只要出现「X 的爸爸是 Y」
# 或「X 是 Y 的哥哥」，两端任何未知专名都能按人物猜出来，不必逐个收词。
KIN_TERMS: tuple[str, ...] = (
    "爸爸", "妈妈", "父亲", "母亲", "哥哥", "姐姐", "弟弟", "妹妹",
    "爷爷", "奶奶", "外公", "外婆", "叔叔", "阿姨", "舅舅", "姑姑",
    "伯伯", "妻子", "丈夫", "老婆", "老公", "儿子", "女儿",
    # 兄弟姐妹 / 表亲 / 姻亲 / 师徒同门
    "师兄", "师姐", "师弟", "师妹", "表哥", "表姐", "表弟", "表妹",
    "堂哥", "堂姐", "堂弟", "堂妹", "侄子", "侄女", "外甥", "外甥女",
    "儿媳", "女婿", "嫂子", "姐夫", "妹夫", "弟媳", "岳父", "岳母",
    "公公", "婆婆", "干爹", "干妈", "义父", "义母", "祖父", "祖母",
    "孙子", "孙女", "外孙", "外孙女",
)

# 社交角色称谓：同样是封闭小词表，用来识别「X 和 Y 是朋友」「X 是 Y 的老师」
# 这类不依赖词典的日常人际关系。
SOCIAL_ROLES: tuple[str, ...] = (
    "好朋友", "朋友", "同学", "同事", "队友", "搭档", "伙伴", "邻居", "室友",
    "同桌", "网友", "恋人", "情侣", "夫妻", "对手", "敌人", "上司", "下属",
    "老板", "员工", "客户", "老师", "学生", "师傅", "徒弟", "偶像", "粉丝",
)

RELATION_RULES: list[RelationRule] = [
    RelationRule(
        key="acquire", label="收购", color="#f43f5e",
        head_types=("ORG",), tail_types=("ORG",),
        triggers=["收购", "并购", "兼并", "买下", "吞并", "全资收购", "要约收购", "控股收购"],
        description="机构之间的一方取得另一方控制权的交易",
    ),
    RelationRule(
        key="invest", label="投资", color="#ea580c",
        head_types=("ORG", "PERSON"), tail_types=("ORG", "LOC"),
        triggers=["投资", "注资", "入股", "领投", "参投", "增资", "战略投资", "追加投资"],
        description="一方以资金换取另一方股权（或向某地投资）的行为",
    ),
    RelationRule(
        key="control", label="控股", color="#db2777",
        head_types=("ORG", "PERSON"), tail_types=("ORG",),
        triggers=["控股", "持股", "实际控制", "全资控股", "绝对控股"],
        description="一方持有另一方多数股权",
    ),
    RelationRule(
        key="subsidiary", label="子公司", color="#c026d3",
        head_types=("ORG",), tail_types=("ORG",),
        triggers=["子公司", "旗下", "全资子公司", "子品牌", "控股子公司"],
        description="组织之间的隶属与控股关系",
    ),
    RelationRule(
        key="employ", label="任职于", color="#6366f1",
        head_types=("PERSON",), tail_types=("ORG",),
        triggers=list(ROLE_WORDS) + ["任职于", "任职", "担任", "出任", "就职于", "就职",
                                     "入职", "加盟", "履新", "担任董事长"],
        description="人物在某组织担任职务",
    ),
    RelationRule(
        key="appoint", label="任命", color="#7c3aed",
        head_types=("ORG",), tail_types=("PERSON",),
        triggers=["任命", "聘任", "委任", "聘请", "提名", "聘为", "任命为"],
        description="组织对人物的职务任命",
    ),
    RelationRule(
        key="headquarter", label="总部位于", color="#10b981",
        head_types=("ORG",), tail_types=("LOC",),
        triggers=["总部位于", "总部设于", "总部设在", "总部坐落于", "总部在",
                  "总部迁至", "全球总部位于"],
        description="组织总部所在地",
        forward_pair=True,
    ),
    RelationRule(
        key="locate", label="位于", color="#059669",
        head_types=("ORG", "LOC"), tail_types=("LOC",),
        triggers=["位于", "坐落于", "地处", "设在", "落户于", "落户", "迁至"],
        description="实体的地理位置",
        forward_pair=True,
    ),
    RelationRule(
        key="found", label="创立", color="#0891b2",
        head_types=("PERSON",), tail_types=("ORG",),
        triggers=["创始人", "联合创始人", "创立", "创办", "创建", "组建", "发起成立"],
        description="人物创建组织",
    ),
    RelationRule(
        key="founded_at", label="成立于", color="#f59e0b",
        head_types=("ORG",), tail_types=("TIME",),
        triggers=["成立于", "创办于", "始建于", "创立于", "成立"],
        description="组织的成立时间",
    ),
    RelationRule(
        key="graduate", label="毕业于", color="#a855f7",
        head_types=("PERSON",), tail_types=("ORG",),
        triggers=["毕业于", "就读于", "深造于", "考入", "求学于"],
        description="人物的教育背景",
    ),
    RelationRule(
        key="born", label="出生于", color="#8b5cf6",
        head_types=("PERSON",), tail_types=("LOC",),
        triggers=["出生于", "生于", "籍贯", "祖籍"],
        description="人物的出生地",
    ),
    RelationRule(
        key="cooperate", label="合作", color="#0d9488",
        head_types=("ORG",), tail_types=("ORG",),
        triggers=["合作", "战略合作", "联手", "携手", "共建", "联合", "达成合作",
                  "深度合作", "签约合作"],
        description="组织之间的业务协作",
        symmetric=True,
    ),
    RelationRule(
        key="compete", label="竞争", color="#e11d48",
        head_types=("ORG",), tail_types=("ORG",),
        triggers=["竞争", "竞争对手", "竞品", "争夺", "抗衡", "角逐", "对垒",
                  "挤压", "蚕食", "抢占", "瓜分"],
        description="组织之间的市场竞争关系",
        symmetric=True,
    ),
    RelationRule(
        key="supply", label="供应", color="#16a34a",
        head_types=("ORG",), tail_types=("ORG", "PRODUCT"),
        triggers=["供应", "供货", "代工", "采购", "供应商", "独家供应", "配套"],
        description="产业链上下游的供应关系",
    ),
    RelationRule(
        key="sign", label="签署协议", color="#2563eb",
        head_types=("ORG",), tail_types=("ORG",),
        triggers=["签署", "签订", "签约", "达成协议", "签署协议", "订立"],
        description="组织之间签署合作协议",
    ),
    RelationRule(
        key="sue", label="诉讼", color="#b91c1c",
        head_types=("ORG", "PERSON"), tail_types=("ORG", "PERSON"),
        triggers=["起诉", "诉讼", "控告", "索赔", "状告", "侵权诉讼", "提起诉讼"],
        description="主体之间的法律诉讼",
    ),
    RelationRule(
        key="launch", label="发布", color="#0284c7",
        head_types=("ORG",), tail_types=("PRODUCT",),
        triggers=["发布", "推出", "上线", "首发", "开源", "推出新款", "正式发布"],
        description="组织发布产品或技术",
    ),
    RelationRule(
        key="belong", label="隶属于", color="#4d7c0f",
        head_types=("ORG",), tail_types=("ORG",),
        triggers=["隶属于", "隶属", "下属", "归入"],
        description="组织之间的行政隶属关系",
    ),
    # ---- 通用日常关系（不依赖财经领域，覆盖日常文本里的基础表达） ----
    RelationRule(
        key="fond", label="喜欢", color="#ec4899",
        head_types=("PERSON",), tail_types=("PERSON", "PRODUCT", "ORG", "LOC", "CONCEPT"),
        triggers=["喜欢", "喜爱", "爱好", "偏爱", "钟爱", "热爱", "爱吃", "爱喝",
                  "爱看", "爱玩", "爱听", "爱读", "迷恋", "迷上"],
        description="人物对人、事物或活动的喜好",
        backfill=True,
    ),
    RelationRule(
        key="reside", label="居住在", color="#14b8a6",
        head_types=("PERSON",), tail_types=("LOC",),
        triggers=["住在", "居住于", "居住在", "定居于", "定居在", "家住", "生活在"],
        description="人物长期居住的地点",
        backfill=True,
    ),
    RelationRule(
        key="author", label="创作", color="#a16207",
        head_types=("PERSON",), tail_types=("PRODUCT",),
        triggers=["作者", "创作者", "著者", "创作", "撰写", "著有", "编写"],
        description="人物创作的作品",
        backfill=True,
    ),
    # 亲属称谓是封闭小词表（不像人名/物名是开放集合）：只要句子里出现
    # 「X 的爸爸是 Y」，两端是任何未知专名都能按人物回填，不必逐个收词。
    RelationRule(
        key="kin", label="亲属", color="#db2777",
        head_types=("PERSON",), tail_types=("PERSON",),
        triggers=list(KIN_TERMS),
        description="人物之间的亲属关系（爸爸 / 妈妈 / 哥哥 / 姐姐等）",
        backfill=True,
    ),
    # 开放谓词兜底：动词不在任何触发词表里时，由 open_rel.py 用「主语+动词+宾语」
    # 直接以句中动词命名关系，避免为每个新动词往词典里补一条规则。
    RelationRule(
        key="action", label="动作", color="#64748b",
        head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT"),
        tail_types=("PERSON", "ORG", "LOC", "PRODUCT", "TIME", "MONEY", "CONCEPT"),
        triggers=[],
        description="开放谓词兜底：未登记触发词的动词按主谓宾结构动态命名（关系标签取句中动词）",
    ),
    RelationRule(
        key="social", label="社交", color="#0891b2",
        head_types=("PERSON",), tail_types=("PERSON",),
        triggers=[],
        description="人物之间的社交关系（朋友 / 同学 / 同事 / 老师 / 学生等）",
    ),
    RelationRule(
        key="study", label="就读", color="#2563eb",
        head_types=("PERSON",), tail_types=("ORG",),
        triggers=[],
        description="人物在某学校读书学习",
    ),
    # 系词属性兜底：由 copula.py 处理「A 是 B / A 属于 B / 什么是 X」，
    # 不靠触发词扫描，避免「是」这个高频字干扰其他规则。
    RelationRule(
        key="is_a", label="是", color="#475569",
        head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT", "TIME", "MONEY"),
        tail_types=("CONCEPT",),
        triggers=[],
        description="判断句表达的类属或身份属性（A 是 B / A 是一名 B / A 属于 B）",
    ),
    # 属性句兜底：由 attr.py 处理「X 很/非常 + 形容词」「X 是 形容词 的」「X 又…又…」，
    # 不靠触发词扫描，避免程度副词（很 / 太 / 真…）作为高频虚词污染其他规则。
    RelationRule(
        key="has_attr",
        label="属性",
        color="#0d9488",
        head_types=("PERSON", "ORG", "LOC", "PRODUCT", "CONCEPT", "TIME", "MONEY"),
        tail_types=("ATTR",),
        triggers=[],
        description="属性句：主语具有某种性质（X 很/真/非常 + 形容词、X 是 形容词 的、X 又 A 又 B）",
    ),
]

RELATION_MAP: dict[str, RelationRule] = {r.key: r for r in RELATION_RULES}

# 职务类触发词（不含"创始人"，避免与 found 规则冲突）
EMPLOY_ROLE_WORDS = [w for w in ROLE_WORDS if w not in ("创始人", "联合创始人")]
_employ = RELATION_MAP["employ"]
RELATION_RULES = [
    dataclasses.replace(_employ, triggers=[t for t in _employ.triggers if t not in ("创始人", "联合创始人")])
    if r.key == "employ" else r
    for r in RELATION_RULES
]
RELATION_MAP = {r.key: r for r in RELATION_RULES}

# 触发词索引：触发词 -> [规则]（长词优先）
TRIGGER_INDEX: dict[str, list[RelationRule]] = {}
for _rule in RELATION_RULES:
    for _t in _rule.triggers:
        TRIGGER_INDEX.setdefault(_t, []).append(_rule)

TRIGGERS_BY_LENGTH: list[str] = sorted(TRIGGER_INDEX.keys(), key=len, reverse=True)

# 语义对称的关系（可用于生成反向提示）
SYMMETRIC_RELATIONS = {r.key for r in RELATION_RULES if r.symmetric}

# 特殊句式模板：在"实体掩码句"（实体被替换为 \ue000N\ue001 标记）上匹配。
# 元组含义：(正则模板, 关系 key, 头实体占位符序号, 尾实体占位符序号)
# 注意 subsidiary 约定为 子公司→母公司："X 成为 Y 的子公司" 头是 X、尾是 Y。
SPECIAL_PATTERNS: list[tuple[str, str, int, int]] = [
    # 子公司 / 控股
    (r"{0}(?:将|已|正式)?(?:成为|变为|变身){1}的(?:全资|控股)?子公司", "subsidiary", 0, 1),
    (r"{0}的(?:全资|控股)?子公司(?:是|为|包括)?{1}", "subsidiary", 1, 0),
    # 控股：「A（宣布已）完成对 B 的控股」——「控股」是名词，右侧没有宾语，触发词扫描找不到尾实体；
    # 「A 通过旗下子公司间接控股 B」——两实体之间隔着修饰语，超出普通触发词的就近配对。
    # 中间片段不允许跨分句、不允许夹别的实体（\ue000 是实体占位符），避免远距离误配。
    (r"{0}[^，。；！？\ue000]{0,12}?对{1}的(?:间接|直接|全资|绝对)?控股", "control", 0, 1),
    (r"{0}[^，。；！？\ue000]{0,14}?(?:间接|直接|全资|绝对)?控股(?:了)?{1}", "control", 0, 1),
    # 收购（主动 + 被动）
    (r"{0}(?:宣布)?(?:正式|全资)?(?:收购|并购|兼并)(?:了)?{1}", "acquire", 0, 1),
    (r"{0}(?:被|由){1}(?:全资|正式|整体)?(?:收购|并购|兼并)", "acquire", 1, 0),
    # 投资（主动 + 获得投资）
    (r"{0}(?:宣布)?(?:战略)?(?:投资|注资|入股)(?:了)?{1}", "invest", 0, 1),
    (r"{0}(?:宣布)?(?:获得|完成){1}(?:的)?(?:战略)?(?:投资|融资|注资)", "invest", 1, 0),
    # "A 在上海投资建厂" 这类"向某地投资"的表达
    (r"{0}(?:宣布)?(?:计划)?在{1}(?:投资|建设|设厂|兴建|建厂|落地)", "invest", 0, 1),
    # 创始人 / 高管
    (r"{0}(?:是|为){1}的(?:联合)?创始人", "found", 0, 1),
    (r"{0}的(?:联合)?创始人(?:是|为)?{1}", "found", 1, 0),
    (r"{0}(?:是|为){1}的(?:CEO|总裁|董事长|总经理|首席技术官)", "employ", 0, 1),
    (r"{0}的(?:CEO|总裁|董事长|总经理|首席技术官)(?:是|为)?{1}", "employ", 1, 0),
    # 任命
    (r"{0}(?:宣布)?(?:任命|聘任|委任){1}(?:为|担任)", "appoint", 0, 1),
    # 总部 / 位置
    (r"{0}(?:的)?(?:全球)?总部(?:位于|设于|设在|坐落于){1}", "headquarter", 0, 1),
    (r"{0}(?:的)?(?:总部)?(?:位于|坐落于|设在|设于){1}", "locate", 0, 1),
    # 签约
    (r"{0}与{1}(?:正式)?(?:签署|签订|达成)(?:战略)?(?:合作)?(?:协议)", "sign", 0, 1),
    # 作品与作者（书名号被掩码留在实体右侧，故允许可选的 》，例如「《三体》的作者是刘慈欣」）
    (r"{0}》?的(?:作者|创作者|著者)(?:是|为)?{1}", "author", 1, 0),
    (r"{0}(?:是|为){1}》?的(?:作者|创作者|著者)", "author", 0, 1),
    # 亲属：「X 是 Y 的哥哥」→ X 是 Y 的哥哥（正序「X 的哥哥是 Y」走触发词即可）
    (r"{0}(?:是|为){1}的(?:" + "|".join(KIN_TERMS) + r")", "kin", 0, 1),
    # 社交：「X 和 Y 是朋友」「X 是 Y 的老师」
    (r"{0}(?:和|与|跟|同){1}(?:是|为)(?:" + "|".join(SOCIAL_ROLES) + r")", "social", 0, 1),
    (r"{0}(?:是|为){1}的(?:" + "|".join(SOCIAL_ROLES) + r")", "social", 0, 1),
    (r"{0}的(?:" + "|".join(SOCIAL_ROLES) + r")(?:是|为){1}", "social", 0, 1),
    # 就读 / 工作：「X 在 Y 读书」「X 在 Y 工作」
    (r"{0}在{1}(?:读书|就读|学习|上学|深造)", "study", 0, 1),
    (r"{0}在{1}(?:工作|上班|任职)", "employ", 0, 1),
]

# 触发词容错：允许在触发词内部插入 0~3 个副词性单字（"总部仍位于""总部现已设在"）。
# 元组含义：(正则模板, 展示用触发词, 关系 key 列表)
FLEXIBLE_TRIGGERS: list[tuple[str, str, tuple[str, ...]]] = [
    (r"总部[仍现先将已正式目前又再均]{0,3}(?:位于|设于|设在|坐落于|落户于|落户|在)",
     "总部位于", ("headquarter",)),
]


def relation_catalog() -> list[dict]:
    """供前端展示的关系类型目录（含用户动态注册的关系类型）。"""
    rules = list(RELATION_RULES) + [
        RELATION_MAP[k] for k in _DYNAMIC_RELATION_KEYS if k in RELATION_MAP
    ]
    return [
        {
            "key": r.key,
            "label": r.label,
            "color": r.color,
            "description": r.description,
            "head_types": list(r.head_types),
            "tail_types": list(r.tail_types),
        }
        for r in rules
    ]


def entity_catalog() -> list[dict]:
    return [
        {"key": k, "label": v["label"], "color": v["color"]}
        for k, v in ENTITY_TYPES.items()
    ]


# --------------------------------------------------------------------------- #
# 自定义触发词热更新
#
# relation.py 在模块级 `from .lexicon import TRIGGER_INDEX, TRIGGERS_BY_LENGTH`，
# 拿到的是同一个 dict / list 对象。因此这里**原地**清空再填充，改动立刻对
# 抽取器可见，不需要重建 RelationExtractor，也不碰内置规则目录与配色。
# --------------------------------------------------------------------------- #
import threading  # noqa: E402  (放在末尾是为了让上面的资源定义先完成)

_BASE_TRIGGER_INDEX: dict[str, list[RelationRule]] = {
    t: list(rules) for t, rules in TRIGGER_INDEX.items()
}
_TRIGGER_LOCK = threading.Lock()
_LAST_TRIGGER_SIGNATURE: tuple = ()
_DYNAMIC_RELATION_KEYS: set[str] = set()


def apply_custom_triggers(
    extra: dict[str, list[str]] | None,
    custom_relations: list[dict] | None = None,
) -> None:
    """把用户配置的触发词与自定义关系类型并入索引；签名未变时是 O(1) 空操作。

    custom_relations 每项形如：
        {"key": "like", "label": "喜爱", "head_types": ["PERSON"],
         "tail_types": ["PRODUCT"], "triggers": ["爱吃", "喜欢"]}
    动态构造的 RelationRule 与内置规则平等参与触发词扫描与解释生成。
    """
    global _LAST_TRIGGER_SIGNATURE
    source = extra or {}
    relations = custom_relations or []
    signature = (
        tuple(sorted((k, tuple(sorted(v))) for k, v in source.items())),
        tuple(sorted(
            (r.get("key", ""), r.get("label", ""),
             tuple(r.get("head_types", [])), tuple(r.get("tail_types", [])),
             tuple(sorted(r.get("triggers", []))))
            for r in relations
        )),
    )
    with _TRIGGER_LOCK:
        if signature == _LAST_TRIGGER_SIGNATURE:
            return
        # 先清理上一轮的动态规则，再重建，避免重复叠加
        for key in list(RELATION_MAP):
            if key in _DYNAMIC_RELATION_KEYS:
                del RELATION_MAP[key]
        _DYNAMIC_RELATION_KEYS.clear()

        dynamic_rules: list[RelationRule] = []
        for item in relations:
            key = (item.get("key") or "").strip()
            label = (item.get("label") or "").strip()
            head_types = tuple(item.get("head_types") or ())
            tail_types = tuple(item.get("tail_types") or ())
            triggers = [str(t).strip() for t in (item.get("triggers") or []) if str(t).strip()]
            if not (key and label and head_types and tail_types and triggers):
                continue
            if any(t not in ENTITY_TYPES for t in head_types + tail_types):
                continue
            rule = RelationRule(
                key=key, label=label,
                color=item.get("color") or "#64748b",
                head_types=head_types, tail_types=tail_types,
                triggers=tuple(dict.fromkeys(triggers)),
                description=item.get("description") or "用户自定义关系类型",
                symmetric=bool(item.get("symmetric", False)),
                window=int(item.get("window", 22)),
            )
            dynamic_rules.append(rule)
            RELATION_MAP[key] = rule
            if rule.symmetric:
                SYMMETRIC_RELATIONS.add(key)
            else:
                SYMMETRIC_RELATIONS.discard(key)
            _DYNAMIC_RELATION_KEYS.add(key)

        index = {t: list(rules) for t, rules in _BASE_TRIGGER_INDEX.items()}
        for rule in dynamic_rules:
            for trig in rule.triggers:
                bucket = index.setdefault(trig, [])
                if rule not in bucket:
                    bucket.append(rule)
        for key, triggers in source.items():
            rule = RELATION_MAP.get(key)
            if rule is None:
                continue
            for trig in triggers:
                trig = (trig or "").strip()
                if len(trig) < 2:
                    continue
                bucket = index.setdefault(trig, [])
                if rule not in bucket:
                    bucket.append(rule)
        TRIGGER_INDEX.clear()
        TRIGGER_INDEX.update(index)
        TRIGGERS_BY_LENGTH[:] = sorted(index.keys(), key=len, reverse=True)
        _LAST_TRIGGER_SIGNATURE = signature


# --------------------------------------------------------------------------- #
# 通用领域词典包（平权、可叠加、可扩展）
#
# 所有包地位相同，不设"主域"或"冻结层"：
# * common   —— 公共知识最小集（国家地区与通用地名）
# * business —— 企业 / 人物 / 产品实例（原内置词表，按领域包平权挂载）
# 可通过 register_domain_pack 注册任意新包，抽取时按需叠加。
# --------------------------------------------------------------------------- #

DOMAIN_PACKS: dict[str, dict[str, list[str]]] = {
    "common": {
        "ORG": [], "PERSON": [], "LOC": list(LOC_GAZETTEER), "PRODUCT": [],
    },
    "business": {
        "ORG": list(ORG_GAZETTEER), "PERSON": list(PERSON_GAZETTEER),
        "LOC": [], "PRODUCT": list(PRODUCT_GAZETTEER),
    },
}
DEFAULT_DOMAIN_PACKS: tuple[str, ...] = ("common", "business")
_GAZETTEER_TARGETS = {
    "ORG": "ORG_GAZETTEER", "PERSON": "PERSON_GAZETTEER",
    "LOC": "LOC_GAZETTEER", "PRODUCT": "PRODUCT_GAZETTEER",
}
_LAST_PACK_SIGNATURE: tuple[str, ...] | None = None


def register_domain_pack(name: str, terms: dict | list[dict]) -> None:
    """注册一个与其他包平权的领域词典包。

    terms 支持两种形式：
    * {"ORG": [...], "PERSON": [...], "LOC": [...], "PRODUCT": [...]}
    * [{"text": "猪猪侠", "type": "PERSON"}, ...]
    """
    key = (name or "").strip()
    if not key:
        raise ValueError("领域包名称不能为空")
    pack = {t: [] for t in _GAZETTEER_TARGETS}
    if isinstance(terms, dict):
        for t, words in terms.items():
            if t in pack:
                pack[t] = [str(w).strip() for w in (words or []) if str(w).strip()]
    else:
        for item in terms:
            word = str(item.get("text", "")).strip()
            etype = str(item.get("type", "")).strip().upper()
            if word and etype in pack:
                pack[etype].append(word)
    with _TRIGGER_LOCK:
        DOMAIN_PACKS[key] = pack
        global _LAST_PACK_SIGNATURE
        _LAST_PACK_SIGNATURE = None  # 使当前活动包重新合并


def apply_domain_packs(packs: Sequence[str] | None = None) -> tuple[str, ...]:
    """按给定包集合合并词典，原地更新四个词表；签名未变时是 O(1) 空操作。

    注意：jieba 的默认词典与 HMM 词性识别不受领域包开关影响。卸载某个包
    后，词典来源（gazetteer）不再命中该包词条，但 jieba 自带词仍可能经
    词性兜底（pos）产出较短实体，这是通用规则层的正常行为。
    """
    global _LAST_PACK_SIGNATURE
    names = tuple(dict.fromkeys(packs or DEFAULT_DOMAIN_PACKS))
    with _TRIGGER_LOCK:
        if names == _LAST_PACK_SIGNATURE:
            return names
        merged = {t: [] for t in _GAZETTEER_TARGETS}
        seen = {t: set() for t in _GAZETTEER_TARGETS}
        for name in names:
            pack = DOMAIN_PACKS.get(name)
            if not pack:
                continue
            for t, words in pack.items():
                if t not in merged:
                    continue
                for w in words:
                    if w and w not in seen[t]:
                        seen[t].add(w)
                        merged[t].append(w)
        for t, attr in _GAZETTEER_TARGETS.items():
            globals()[attr][:] = merged[t]
        _LAST_PACK_SIGNATURE = names
    return names


def domain_pack_catalog() -> list[dict]:
    """供前端展示当前可用的领域包。"""
    return [
        {"name": name, "counts": {t: len(words) for t, words in pack.items()}}
        for name, pack in DOMAIN_PACKS.items()
    ]
