# LLMからのJSON形式の表情データをシェイプキーに反映するアドオン

bl_info = {
    "name": "Shape Key Controller from JSON",
    "author": "Your Name",
    "version": (1, 0, 0),
    "blender": (4, 0, 0),
    "location": "3D View > Sidebar > Shape Key",
    "description": "Apply shape key values from LLM-generated JSON data",
    "category": "Object",
}

import bpy
import json
import requests
import time
import os
from datetime import datetime
from bpy.props import StringProperty, BoolProperty, EnumProperty, FloatProperty, IntProperty, CollectionProperty
from bpy.types import Operator, Panel, PropertyGroup, AddonPreferences, UIList

# --- アドオン設定 ---
class SHAPEKEY_AddonPreferences(AddonPreferences):
    bl_idname = __name__
    
    # OpenAI設定
    openai_api_key: StringProperty(
        name="API Key",
        description="OpenAI API key",
        default="",
        subtype='PASSWORD'
    )
    
    openai_model: StringProperty(
        name="Model",
        description="Model name",
        default="gpt-4o-mini"
    )
    
    # Claude設定
    claude_api_key: StringProperty(
        name="API Key",
        description="Anthropic API key",
        default="",
        subtype='PASSWORD'
    )
    
    claude_model: StringProperty(
        name="Model",
        description="Model name",
        default="claude-3-5-sonnet-20241022"
    )
    
    # Gemini設定
    gemini_api_key: StringProperty(
        name="API Key",
        description="Google API key",
        default="",
        subtype='PASSWORD'
    )
    
    gemini_model: StringProperty(
        name="Model",
        description="Model name",
        default="gemini-2.0-flash-exp"
    )
    
    # カスタムLLM設定
    custom_api_url: StringProperty(
        name="API URL",
        description="Custom API endpoint",
        default="http://localhost:11434/v1/chat/completions"
    )
    
    custom_api_key: StringProperty(
        name="API Key",
        description="Custom API key (optional)",
        default="",
        subtype='PASSWORD'
    )
    
    custom_model: StringProperty(
        name="Model",
        description="Model name",
        default="llama2"
    )
    
    # 実験データ保存先
    export_directory: StringProperty(
        name="Export Directory",
        description="Directory to save experiment data",
        default="//experiment_data",
        subtype='DIR_PATH'
    )
    
    def draw(self, context):
        layout = self.layout
        
        # OpenAI
        box = layout.box()
        box.label(text="OpenAI Settings:", icon='LIGHT_SUN')
        box.prop(self, "openai_api_key")
        box.prop(self, "openai_model")
        box.label(text="API: https://platform.openai.com/api-keys", icon='URL')
        
        # Claude
        box = layout.box()
        box.label(text="Claude (Anthropic) Settings:", icon='TRACKING')
        box.prop(self, "claude_api_key")
        box.prop(self, "claude_model")
        box.label(text="API: https://console.anthropic.com/", icon='URL')
        
        # Gemini
        box = layout.box()
        box.label(text="Gemini (Google) Settings:", icon='LIGHT_AREA')
        box.prop(self, "gemini_api_key")
        box.prop(self, "gemini_model")
        box.label(text="API: https://makersuite.google.com/app/apikey", icon='URL')
        
        # Custom LLM
        box = layout.box()
        box.label(text="Custom LLM Settings (Ollama, etc.):", icon='SETTINGS')
        box.prop(self, "custom_api_url")
        box.prop(self, "custom_api_key")
        box.prop(self, "custom_model")
        
        # Export
        box = layout.box()
        box.label(text="Experiment Data:", icon='DISK_DRIVE')
        box.prop(self, "export_directory")

# --- 実験履歴アイテム ---
class SHAPEKEY_PG_ExperimentItem(PropertyGroup):
    """実験履歴の各アイテム"""
    timestamp: StringProperty(name="Timestamp")
    llm_provider: StringProperty(name="LLM Provider")
    model_name: StringProperty(name="Model")
    prompt: StringProperty(name="Prompt")
    system_prompt: StringProperty(name="System Prompt")
    recipe_json: StringProperty(name="Recipe JSON")
    reasoning: StringProperty(name="Reasoning")
    temperature: FloatProperty(name="Temperature")
    response_time: FloatProperty(name="Response Time (s)")

# --- プロパティグループ ---
class SHAPEKEY_PG_Properties(PropertyGroup):
    """アドオンで使用するプロパティを保存"""
    json_input: StringProperty(
        name="JSON Input",
        description="Enter JSON data from LLM (e.g., ChatGPT)",
        default='{"mouthSmileLeft": 0.8, "mouthSmileRight": 0.8}',
        maxlen=10000
    )
    
    prompt_input: StringProperty(
        name="Prompt",
        description="Enter expression description (e.g., '怒り狂った表情')",
        default="笑顔",
        maxlen=1000
    )
    
    # LLM選択
    llm_provider: EnumProperty(
        name="LLM Provider",
        description="Select LLM provider",
        items=[
            ('OPENAI', "OpenAI", "Use OpenAI API (GPT-4, GPT-3.5, etc.)"),
            ('CLAUDE', "Claude", "Use Anthropic Claude API"),
            ('GEMINI', "Gemini", "Use Google Gemini API"),
            ('CUSTOM', "Custom", "Use custom API endpoint (Ollama, etc.)")
        ],
        default='OPENAI'
    )
    
    # パラメータ
    temperature: FloatProperty(
        name="Temperature",
        description="Sampling temperature (0.0 = deterministic, 1.0 = creative)",
        default=0.7,
        min=0.0,
        max=2.0
    )
    
    # システムプロンプトテンプレート選択
    prompt_template: EnumProperty(
        name="Prompt Template",
        description="Select system prompt template",
        items=[
            ('DEFAULT', "Default (ARKit)", "Standard ARKit 52 shape keys"),
            ('DETAILED', "Detailed Analysis", "More detailed reasoning"),
            ('SIMPLE', "Simple", "Simplified instructions"),
            ('CUSTOM', "Custom", "Use custom system prompt")
        ],
        default='DEFAULT'
    )
    
    # カスタムシステムプロンプト
    custom_system_prompt: StringProperty(
        name="Custom System Prompt",
        description="Custom system prompt for experiments",
        default="",
        maxlen=10000
    )
    
    show_reasoning: BoolProperty(
        name="Show Reasoning",
        description="Display the reasoning from LLM response",
        default=True
    )
    
    # 実験モード
    experiment_mode: BoolProperty(
        name="Experiment Mode",
        description="Enable experiment tracking and data export",
        default=False
    )
    
    # 実験履歴
    experiment_history: CollectionProperty(type=SHAPEKEY_PG_ExperimentItem)
    experiment_history_index: IntProperty()
    
    # UIの展開状態
    show_advanced: BoolProperty(
        name="Show Advanced Settings",
        default=False
    )

# --- オペレーター：JSONをパースしてシェイプキーに適用 ---
class SHAPEKEY_OT_ApplyFromJSON(Operator):
    bl_idname = "shapekey.apply_from_json"
    bl_label = "Apply Shape Keys from JSON"
    bl_description = "Parse JSON data and apply values to shape keys of selected object"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.shapekey_props
        obj = context.active_object
        
        # オブジェクトが選択されているか確認
        if not obj:
            self.report({'ERROR'}, "No object selected")
            return {'CANCELLED'}
        
        # シェイプキーが存在するか確認
        if not obj.data.shape_keys or not obj.data.shape_keys.key_blocks:
            self.report({'ERROR'}, "Selected object has no shape keys")
            return {'CANCELLED'}
        
        # JSONをパース
        try:
            json_data = json.loads(props.json_input)
        except json.JSONDecodeError as e:
            self.report({'ERROR'}, f"Invalid JSON format: {str(e)}")
            return {'CANCELLED'}
        
        # JSONデータからシェイプキーに値を適用
        applied_count = 0
        not_found = []
        
        for key_name, value in json_data.items():
            # シェイプキーが存在するか確認
            if key_name in obj.data.shape_keys.key_blocks:
                try:
                    # 値を0.0〜1.0の範囲にクランプ
                    clamped_value = max(0.0, min(1.0, float(value)))
                    obj.data.shape_keys.key_blocks[key_name].value = clamped_value
                    applied_count += 1
                except (ValueError, TypeError):
                    self.report({'WARNING'}, f"Invalid value for '{key_name}': {value}")
            else:
                not_found.append(key_name)
        
        # 結果をレポート
        message = f"Applied {applied_count} shape key(s)"
        if not_found:
            message += f". Not found: {', '.join(not_found)}"
        
        self.report({'INFO'}, message)
        return {'FINISHED'}

# --- オペレーター：現在のシェイプキーをJSON形式で表示 ---
class SHAPEKEY_OT_ExportToJSON(Operator):
    bl_idname = "shapekey.export_to_json"
    bl_label = "Export Shape Keys to JSON"
    bl_description = "Export current shape key values as JSON format"
    bl_options = {'REGISTER'}

    def execute(self, context):
        obj = context.active_object
        
        if not obj:
            self.report({'ERROR'}, "No object selected")
            return {'CANCELLED'}
        
        if not obj.data.shape_keys or not obj.data.shape_keys.key_blocks:
            self.report({'ERROR'}, "Selected object has no shape keys")
            return {'CANCELLED'}
        
        # シェイプキーの値を辞書に格納（Basisは除外）
        shape_key_data = {}
        for key_block in obj.data.shape_keys.key_blocks:
            if key_block.name != "Basis":  # Basisキーは通常除外
                shape_key_data[key_block.name] = round(key_block.value, 3)
        
        # JSON文字列に変換
        json_output = json.dumps(shape_key_data, indent=2, ensure_ascii=False)
        
        # プロパティに設定
        context.scene.shapekey_props.json_input = json_output
        
        # クリップボードにコピー
        context.window_manager.clipboard = json_output
        
        self.report({'INFO'}, f"Exported {len(shape_key_data)} shape key(s) to JSON (copied to clipboard)")
        return {'FINISHED'}
# --- ヘルパー関数 ---
def get_system_prompt(template_type, custom_prompt=""):
    """システムプロンプトを取得"""
    
    arkit_shapes = {
        "browInnerUp": 0.0, "browDownLeft": 0.0, "browDownRight": 0.0,
        "browOuterUpLeft": 0.0, "browOuterUpRight": 0.0,
        "eyeLookUpLeft": 0.0, "eyeLookUpRight": 0.0,
        "eyeLookDownLeft": 0.0, "eyeLookDownRight": 0.0,
        "eyeLookInLeft": 0.0, "eyeLookInRight": 0.0,
        "eyeLookOutLeft": 0.0, "eyeLookOutRight": 0.0,
        "eyeBlinkLeft": 0.0, "eyeBlinkRight": 0.0,
        "eyeSquintLeft": 0.0, "eyeSquintRight": 0.0,
        "eyeWideLeft": 0.0, "eyeWideRight": 0.0,
        "cheekPuff": 0.0, "cheekSquintLeft": 0.0, "cheekSquintRight": 0.0,
        "noseSneerLeft": 0.0, "noseSneerRight": 0.0,
        "jawOpen": 0.0, "jawForward": 0.0, "jawLeft": 0.0, "jawRight": 0.0,
        "mouthFunnel": 0.0, "mouthPucker": 0.0,
        "mouthLeft": 0.0, "mouthRight": 0.0,
        "mouthRollUpper": 0.0, "mouthRollLower": 0.0,
        "mouthShrugUpper": 0.0, "mouthShrugLower": 0.0,
        "mouthClose": 0.0,
        "mouthSmileLeft": 0.0, "mouthSmileRight": 0.0,
        "mouthFrownLeft": 0.0, "mouthFrownRight": 0.0,
        "mouthDimpleLeft": 0.0, "mouthDimpleRight": 0.0,
        "mouthUpperUpLeft": 0.0, "mouthUpperUpRight": 0.0,
        "mouthLowerDownLeft": 0.0, "mouthLowerDownRight": 0.0,
        "mouthPressLeft": 0.0, "mouthPressRight": 0.0,
        "mouthStretchLeft": 0.0, "mouthStretchRight": 0.0,
        "tongueOut": 0.0
    }
    
    if template_type == 'CUSTOM':
        return custom_prompt
    
    elif template_type == 'SIMPLE':
        return f"""You are an AI assistant for generating 3D character facial expressions.
Output JSON with 'recipe' (shape key values 0.0-1.0) and 'reasoning' (explanation in Japanese).
Use only these ARKit shape keys:
{json.dumps(list(arkit_shapes.keys()), ensure_ascii=False)}"""
    
    elif template_type == 'DETAILED':
        return f"""あなたは、Blenderアドオンで使用される3Dキャラクターの表情生成AIアシスタントです。

以下の制約条件と知識ベースを厳密に守り、ユーザーの指示を達成してください。

[制約条件]

1. 出力は必ずJSON形式とし、以下の2つのトップレベルキーを含めてください。
    - `recipe`: (シェイプキー名と値のペア)
    - `reasoning`: (推論過程の詳細な日本語テキスト)
2. `recipe`内の値は、必ず0.0から1.0の範囲の小数にしてください。
3. `recipe`には、[シェイプキー名リスト]に含まれるキー名のみを使用してください。
4. `reasoning`には、以下の内容を詳細に含めてください。
    - ユーザーのニュアンスに対応するため、どのシェイプキーの数値をどのように調整したか
    - その表情の核となるシェイプキーとその理由
    - 表情の微妙なニュアンスをどう表現したか
    - 左右対称性や非対称性の考慮
    - 文化的・心理学的な表情の解釈

[知識ベース: ARKit 52種 シェイプキー名リスト]

以下のJSONに含まれるキー名のみを使用してください。
{json.dumps(arkit_shapes, indent=2, ensure_ascii=False)}

[表情生成のガイドライン]
- 自然で人間らしい表情を心がける
- 複数のシェイプキーを組み合わせて微妙なニュアンスを表現
- 過度な値は避け、リアリティを保つ
- 左右のバランスを考慮（非対称な表情の場合は意図的に）"""
    
    else:  # DEFAULT
        return f"""あなたは、Blenderアドオンで使用される3Dキャラクターの表情生成AIアシスタントです。

以下の制約条件と知識ベースを厳密に守り、ユーザーの指示を達成してください。

---

[制約条件]

1. 出力は必ずJSON形式とし、以下の2つのトップレベルキーを含めてください。
    - `recipe`: (シェイプキー名と値のペア)
    - `reasoning`: (推論過程の日本語テキスト)
2. `recipe`内の値は、必ず0.0から1.0の範囲の小数にしてください。
3. `recipe`には、[シェイプキー名リスト]に含まれるキー名のみを使用してください。
4. `reasoning`には、以下の内容を必ず含めてください。
    - ユーザーのニュアンスに対応するため、どのシェイプキーの数値をどのように調整したか。
    - その表情の核となるシェイプキーとその理由

[知識ベース: ARKit 52種 シェイプキー名リスト]

以下のJSONに含まれるキー名のみを使用してください。
以下のJSONはキー名と現在の値を示しています。
{json.dumps(arkit_shapes, indent=2, ensure_ascii=False)}
"""
# --- オペレーター：LLMから表情を生成 ---
class SHAPEKEY_OT_GenerateFromLLM(Operator):
    bl_idname = "shapekey.generate_from_llm"
    bl_label = "Generate Expression from LLM"
    bl_description = "Use LLM to generate shape key values from natural language description"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.shapekey_props
        preferences = context.preferences.addons[__name__].preferences
        
        obj = context.active_object
        if not obj:
            self.report({'ERROR'}, "No object selected")
            return {'CANCELLED'}
        
        if not obj.data.shape_keys or not obj.data.shape_keys.key_blocks:
            self.report({'ERROR'}, "Selected object has no shape keys")
            return {'CANCELLED'}
        
        # LLMプロバイダーに応じたAPI設定を取得
        provider = props.llm_provider
        api_key = ""
        api_url = ""
        model_name = ""
        
        if provider == 'OPENAI':
            api_key = preferences.openai_api_key
            api_url = "https://api.openai.com/v1/chat/completions"
            model_name = preferences.openai_model
        elif provider == 'CLAUDE':
            api_key = preferences.claude_api_key
            api_url = "https://api.anthropic.com/v1/messages"
            model_name = preferences.claude_model
        elif provider == 'GEMINI':
            api_key = preferences.gemini_api_key
            api_url = f"https://generativelanguage.googleapis.com/v1beta/models/{preferences.gemini_model}:generateContent"
            model_name = preferences.gemini_model
        elif provider == 'CUSTOM':
            api_key = preferences.custom_api_key
            api_url = preferences.custom_api_url
            model_name = preferences.custom_model
        
        if not api_key and provider != 'CUSTOM':
            self.report({'ERROR'}, f"{provider} API key not set. Please set it in addon preferences.")
            return {'CANCELLED'}
        
        # システムプロンプトを取得
        system_prompt = get_system_prompt(props.prompt_template, props.custom_system_prompt)
        user_prompt = f"「{props.prompt_input}」を、JSON形式のレシピとして出力してください。"
        
        # リクエスト開始時刻
        start_time = time.time()
        
        try:
            self.report({'INFO'}, f"Generating expression from {provider}...")
            
            # プロバイダーごとのリクエスト形式
            if provider == 'OPENAI' or provider == 'CUSTOM':
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}"
                }
                payload = {
                    "model": model_name,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt}
                    ],
                    "temperature": props.temperature
                }
                if provider == 'OPENAI':
                    payload["response_format"] = {"type": "json_object"}
                
                response = requests.post(api_url, headers=headers, json=payload, timeout=30)
                response.raise_for_status()
                result = response.json()
                content = result['choices'][0]['message']['content']
            
            elif provider == 'CLAUDE':
                headers = {
                    "Content-Type": "application/json",
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01"
                }
                payload = {
                    "model": model_name,
                    "max_tokens": 4096,
                    "system": system_prompt,
                    "messages": [
                        {"role": "user", "content": user_prompt}
                    ],
                    "temperature": props.temperature
                }
                response = requests.post(api_url, headers=headers, json=payload, timeout=30)
                response.raise_for_status()
                result = response.json()
                content = result['content'][0]['text']
            
            elif provider == 'GEMINI':
                headers = {
                    "Content-Type": "application/json"
                }
                payload = {
                    "contents": [{
                        "parts": [{"text": system_prompt + "\n\n" + user_prompt}]
                    }],
                    "generationConfig": {
                        "temperature": props.temperature,
                        "response_mime_type": "application/json"
                    }
                }
                full_url = f"{api_url}?key={api_key}"
                response = requests.post(full_url, headers=headers, json=payload, timeout=30)
                response.raise_for_status()
                result = response.json()
                content = result['candidates'][0]['content']['parts'][0]['text']
            
            # レスポンス時間
            response_time = time.time() - start_time
            
            # JSONをパース
            llm_data = json.loads(content)
            
            if 'recipe' not in llm_data:
                self.report({'ERROR'}, "LLM response missing 'recipe' field")
                return {'CANCELLED'}
            
            recipe = llm_data['recipe']
            reasoning = llm_data.get('reasoning', 'No reasoning provided')
            
            # シェイプキーに適用
            applied_count = 0
            for key_name, value in recipe.items():
                if key_name in obj.data.shape_keys.key_blocks:
                    clamped_value = max(0.0, min(1.0, float(value)))
                    obj.data.shape_keys.key_blocks[key_name].value = clamped_value
                    applied_count += 1
            
            # JSONを入力欄に設定
            props.json_input = json.dumps(recipe, indent=2, ensure_ascii=False)
            
            # 実験モードの場合、履歴に追加
            if props.experiment_mode:
                item = props.experiment_history.add()
                item.timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                item.llm_provider = provider
                item.model_name = model_name
                item.prompt = props.prompt_input
                item.system_prompt = system_prompt
                item.recipe_json = json.dumps(recipe, ensure_ascii=False)
                item.reasoning = reasoning
                item.temperature = props.temperature
                item.response_time = response_time
            
            # reasoningを表示
            if props.show_reasoning:
                self.report({'INFO'}, f"Applied {applied_count} shape keys ({response_time:.2f}s)")
                print("\n" + "="*60)
                print(f"[LLM: {provider} / {model_name}]")
                print(f"[Temperature: {props.temperature}]")
                print(f"[Response Time: {response_time:.2f}s]")
                print("[Reasoning]")
                print(reasoning)
                print("="*60 + "\n")
            else:
                self.report({'INFO'}, f"Applied {applied_count} shape keys from {provider} ({response_time:.2f}s)")
            
            return {'FINISHED'}
            
        except requests.exceptions.RequestException as e:
            self.report({'ERROR'}, f"API request failed: {str(e)}")
            return {'CANCELLED'}
        except json.JSONDecodeError as e:
            self.report({'ERROR'}, f"Failed to parse LLM response: {str(e)}")
            return {'CANCELLED'}
        except Exception as e:
            self.report({'ERROR'}, f"Error: {str(e)}")
            return {'CANCELLED'}
# --- オペレーター:実験履歴をクリア ---
class SHAPEKEY_OT_ClearHistory(Operator):
    bl_idname = "shapekey.clear_history"
    bl_label = "Clear Experiment History"
    bl_description = "Clear all experiment history"
    bl_options = {'REGISTER'}

    def execute(self, context):
        props = context.scene.shapekey_props
        props.experiment_history.clear()
        self.report({'INFO'}, "Experiment history cleared")
        return {'FINISHED'}

# --- オペレーター:実験データをエクスポート ---
class SHAPEKEY_OT_ExportExperimentData(Operator):
    bl_idname = "shapekey.export_experiment_data"
    bl_label = "Export Experiment Data"
    bl_description = "Export experiment history to JSON and CSV files"
    bl_options = {'REGISTER'}

    def execute(self, context):
        props = context.scene.shapekey_props
        preferences = context.preferences.addons[__name__].preferences
        
        if len(props.experiment_history) == 0:
            self.report({'WARNING'}, "No experiment data to export")
            return {'CANCELLED'}
        
        # 保存先ディレクトリを解決
        export_dir = bpy.path.abspath(preferences.export_directory)
        if not os.path.exists(export_dir):
            try:
                os.makedirs(export_dir)
            except Exception as e:
                self.report({'ERROR'}, f"Failed to create directory: {str(e)}")
                return {'CANCELLED'}
        
        # ファイル名を生成
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        json_file = os.path.join(export_dir, f"experiment_{timestamp}.json")
        csv_file = os.path.join(export_dir, f"experiment_{timestamp}.csv")
        
        # JSON形式でエクスポート
        export_data = []
        for item in props.experiment_history:
            export_data.append({
                "timestamp": item.timestamp,
                "llm_provider": item.llm_provider,
                "model_name": item.model_name,
                "prompt": item.prompt,
                "system_prompt": item.system_prompt,
                "recipe": json.loads(item.recipe_json),
                "reasoning": item.reasoning,
                "temperature": item.temperature,
                "response_time": item.response_time
            })
        
        try:
            with open(json_file, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, indent=2, ensure_ascii=False)
            
            # CSV形式でもエクスポート（簡易版）
            with open(csv_file, 'w', encoding='utf-8') as f:
                f.write("Timestamp,LLM Provider,Model,Prompt,Temperature,Response Time (s),Recipe JSON,Reasoning\n")
                for item in props.experiment_history:
                    recipe_json_escaped = item.recipe_json.replace('"', '""')
                    reasoning_escaped = item.reasoning.replace('"', '""').replace('\n', ' ')
                    f.write(f'"{item.timestamp}","{item.llm_provider}","{item.model_name}","{item.prompt}",{item.temperature},{item.response_time:.3f},"{recipe_json_escaped}","{reasoning_escaped}"\n')
            
            self.report({'INFO'}, f"Exported {len(props.experiment_history)} experiments")
            print(f"\nExperiment data exported to:")
            print(f"  JSON: {json_file}")
            print(f"  CSV:  {csv_file}\n")
            
            return {'FINISHED'}
        
        except Exception as e:
            self.report({'ERROR'}, f"Export failed: {str(e)}")
            return {'CANCELLED'}
# --- オペレーター：すべてのシェイプキーをリセット ---
class SHAPEKEY_OT_ResetAll(Operator):
    bl_idname = "shapekey.reset_all"
    bl_label = "Reset All Shape Keys"
    bl_description = "Reset all shape key values to 0.0"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        obj = context.active_object
        
        if not obj:
            self.report({'ERROR'}, "No object selected")
            return {'CANCELLED'}
        
        if not obj.data.shape_keys or not obj.data.shape_keys.key_blocks:
            self.report({'ERROR'}, "Selected object has no shape keys")
            return {'CANCELLED'}
        
        # すべてのシェイプキーを0にリセット（Basis除く）
        reset_count = 0
        for key_block in obj.data.shape_keys.key_blocks:
            if key_block.name != "Basis":
                key_block.value = 0.0
                reset_count += 1
        
        self.report({'INFO'}, f"Reset {reset_count} shape key(s)")
        return {'FINISHED'}

# --- UI パネル ---
class SHAPEKEY_PT_MainPanel(Panel):
    bl_idname = "SHAPEKEY_PT_MainPanel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Shape Key'
    bl_label = "Shape Key JSON Controller"

    def draw(self, context):
        layout = self.layout
        
        try:
            props = context.scene.shapekey_props
        except Exception as e:
            layout.label(text=f"Error: {str(e)}", icon='ERROR')
            return
        
        obj = context.active_object
        
        # オブジェクト情報の表示
        box = layout.box()
        if obj:
            box.label(text=f"Active: {obj.name}", icon='OBJECT_DATA')
            try:
                if obj.data.shape_keys and obj.data.shape_keys.key_blocks:
                    box.label(text=f"Shape Keys: {len(obj.data.shape_keys.key_blocks) - 1}", icon='SHAPEKEY_DATA')
                else:
                    box.label(text="No Shape Keys", icon='ERROR')
            except Exception as e:
                box.label(text=f"Shape Key Error: {str(e)}", icon='ERROR')
        else:
            box.label(text="No Object Selected", icon='ERROR')
        
        layout.separator()
        
        # 実験モード
        try:
            box = layout.box()
            row = box.row()
            row.prop(props, "experiment_mode", text="Experiment Mode", icon='EXPERIMENT')
            if props.experiment_mode:
                box.label(text=f"History: {len(props.experiment_history)} experiments", icon='SORTTIME')
                row = box.row(align=True)
                row.operator(SHAPEKEY_OT_ExportExperimentData.bl_idname, icon='EXPORT', text="Export Data")
                row.operator(SHAPEKEY_OT_ClearHistory.bl_idname, icon='TRASH', text="Clear")
        except Exception as e:
            layout.label(text=f"Experiment Mode Error: {str(e)}", icon='ERROR')
            print(f"DEBUG: Experiment mode error: {e}")
            import traceback
            traceback.print_exc()
        
        layout.separator()
        
        # LLM生成セクション
        try:
            box = layout.box()
            box.label(text="LLM Expression Generator:", icon='LIGHTPROBE_CUBEMAP')
            
            # LLMプロバイダー選択
            row = box.row()
            row.prop(props, "llm_provider", expand=True)
            
            # プロンプト入力
            col = box.column(align=True)
            col.prop(props, "prompt_input", text="")
            
            # 詳細設定の表示切替
            row = box.row()
            row.prop(props, "show_advanced", icon='TRIA_DOWN' if props.show_advanced else 'TRIA_RIGHT', 
                     icon_only=True, emboss=False)
            row.label(text="Advanced Settings")
            
            if props.show_advanced:
                col = box.column(align=True)
                col.prop(props, "prompt_template")
                if props.prompt_template == 'CUSTOM':
                    col.prop(props, "custom_system_prompt", text="")
                col.prop(props, "temperature")
            
            col = box.column(align=True)
            col.prop(props, "show_reasoning", text="Show Reasoning in Console")
            col.scale_y = 1.3
            col.operator(SHAPEKEY_OT_GenerateFromLLM.bl_idname, icon='LIGHT_SUN', text="Generate from LLM")
        except Exception as e:
            layout.label(text=f"LLM Section Error: {str(e)}", icon='ERROR')
            print(f"DEBUG: LLM section error: {e}")
            import traceback
            traceback.print_exc()
        
        layout.separator()
        
        # JSON入力欄
        try:
            col = layout.column(align=True)
            col.label(text="JSON Input (Manual):", icon='TEXT')
            col.prop(props, "json_input", text="")
        except Exception as e:
            layout.label(text=f"JSON Input Error: {str(e)}", icon='ERROR')
        
        layout.separator()
        
        # ボタン群
        try:
            col = layout.column(align=True)
            col.scale_y = 1.2
            col.operator(SHAPEKEY_OT_ApplyFromJSON.bl_idname, icon='IMPORT', text="Apply from JSON")
            
            layout.separator()
            
            row = layout.row(align=True)
            row.operator(SHAPEKEY_OT_ExportToJSON.bl_idname, icon='EXPORT', text="Export to JSON")
            row.operator(SHAPEKEY_OT_ResetAll.bl_idname, icon='LOOP_BACK', text="Reset All")
        except Exception as e:
            layout.label(text=f"Buttons Error: {str(e)}", icon='ERROR')
        
        # 使い方の説明
        try:
            layout.separator()
            box = layout.box()
            box.label(text="Quick Guide:", icon='INFO')
            col = box.column(align=True)
            col.scale_y = 0.7
            col.label(text="1. Enable Experiment Mode for research")
            col.label(text="2. Select LLM provider (OpenAI/Claude/Gemini)")
            col.label(text="3. Enter expression description")
            col.label(text="4. Adjust temperature & prompt template")
            col.label(text="5. Generate & compare results")
            col.label(text="6. Export data for analysis")
        except Exception as e:
            print(f"DEBUG: Guide error: {e}")

# --- 登録処理 ---
classes = (
    SHAPEKEY_PG_ExperimentItem,
    SHAPEKEY_AddonPreferences,
    SHAPEKEY_PG_Properties,
    SHAPEKEY_OT_ApplyFromJSON,
    SHAPEKEY_OT_ExportToJSON,
    SHAPEKEY_OT_GenerateFromLLM,
    SHAPEKEY_OT_ClearHistory,
    SHAPEKEY_OT_ExportExperimentData,
    SHAPEKEY_OT_ResetAll,
    SHAPEKEY_PT_MainPanel,
)

def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    
    # プロパティをシーンに登録
    bpy.types.Scene.shapekey_props = bpy.props.PointerProperty(type=SHAPEKEY_PG_Properties)

def unregister():
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    
    # プロパティを削除
    del bpy.types.Scene.shapekey_props

if __name__ == "__main__":
    register()
