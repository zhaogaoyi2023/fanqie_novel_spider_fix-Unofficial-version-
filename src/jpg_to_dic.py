import os
from PIL import Image
import ddddocr
from UI import UI


def _new_ocr():
    """创建 ddddocr 实例，兼容新旧版本的构造参数。"""
    try:
        # 新版本 ddddocr 默认会打印广告，关闭它
        return ddddocr.DdddOcr(show_ad=False)
    except TypeError:
        # 旧版本不支持 show_ad 参数
        return ddddocr.DdddOcr()


def ocr_images_to_dict(folder_path):
    # 初始化结果字典
    results = {}
    stop_loop = False    # 如果变为True则跳出循环
    ocr = _new_ocr()
    # 遍历文件夹中的所有文件
    for file_name in os.listdir(folder_path):
        if stop_loop:
            break
        file_path = os.path.join(folder_path, file_name)
        # 打开图片
        image = Image.open(file_path)
        # ddddocr 单字符识别
        ocr_result = ocr.classification(image)

        ui = UI(image, file_name, ocr_result, stop_loop)
        # 用户按下 ESC 取消时 final_result 为 None，跳过该结果并终止循环
        if ui.final_result is None:
            stop_loop = True
            image.close()
            continue
        results[file_name] = ui.final_result
        print(f"{file_name}:{ui.final_result}")
        image.close()
        stop_loop = ui.stop_loop
    return results


if __name__ == '__main__':
    # 指定文件夹路径
    _folder_path = '../output/wait_for_identify_images'

    # 执行 OCR 识别并交互确认
    results = ocr_images_to_dict(_folder_path)

    # 打印最终结果
    print("\n最终确认的结果:")
    with open("../output/charmap_dic.txt", "w", encoding="utf-8") as f:
        _str = str(results)
        print(_str)
        f.write(_str)
