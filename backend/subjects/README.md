# 学科配置包

这里保存服务端维护的学科配置，供同一套教学工作流使用。新增学科无需复制对话、备课、量表或诊断页面。

当前内置：

| 编号 | 学段 | 示例 |
| --- | --- | --- |
| `primary-science` | 小学一至六年级 | 空气占据空间 |
| `middle-physics` | 初中七至九年级 | 低压串联与并联电路的比较 |

## 配置影响哪些功能

- AI 对话的角色、学段、安全约束与证据表达方式。
- 课件规划、分段编写、科学审稿和问题页修订的共同上下文。
- 图解预设目录：非本学科的预设会进入问题页检查，不能直接通过课件导出前检查。
- 单页 AI 精修的学科要求。
- 实验评价量表的参考维度和学科约束；量表证据仍必须来自本课目标或资料，配置维度不能代替原文依据。
- 诊断流程可通过 `subject_prompt(lesson.subject_id)` 使用相同学科背景。

配置包提供教学与安全约束，不代表已经完成课程标准认证，也不能保证模型不会出错。教师仍需核对生成内容。

## 添加一个配置包

1. 复制一个现有 JSON，改为新的文件名，例如 `middle-chemistry.json`。
2. 将 `id` 改为与文件名一致的编号；填写 `name`、`description`、`grades`、`role`、`safetyRules`、`teachingFocus`、`rubricDimensions` 和完整的 `example`。
3. `diagramPresets` 只能引用 `backend/skill_runtime/diagram_presets.py` 注册过的图解。没有匹配预设时，模型可生成自定义可编辑 `diagram`；不能把不匹配的旧图冒充新图。新几何预设需要单独实现并测试。
4. 根据需要添加 `gradeAliases`，例如“初一”。示例年级必须出现在 `grades` 内。
5. 重启 FastAPI。注册表会验证字段、编号、示例年级和图解引用，并通过 `GET /api/v1/subjects` 提供给前端。
6. 用新学科创建备课包，检查生成内容、量表依据、安全提示及图解，再将它用于真实教学。

JSON 由维护者随源码发布，不执行动态 Python，也不接收学生文档中的配置指令。配置不包含 API 密钥。

## 接口与兼容性

- 课题接口使用 `subjectId`，数据库使用 `lesson_units.subject_id`。
- 对话接口使用 `subject_id`。
- 未传学科时默认 `primary-science`，迁移也会将历史课题归入该学科。
- 历史小学课题年级允许保留原来的自由文本标签；新学科按配置中的年级/别名校验。
- 原小学科学量表的依据指纹保持不变。非默认学科会将学科编号加入依据指纹；切换学科后，旧量表需重新核对，避免误用上一学科的标准。

验证命令：

```powershell
$env:PYTEST_DISABLE_PLUGIN_AUTOLOAD='1'
.\.venv\Scripts\python.exe -m pytest backend/tests/test_subjects.py -q
```
