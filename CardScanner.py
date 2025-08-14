import cv2 as cv
import os
import pytesseract
import re
import requests
import time
from picamera2 import Picamera2


pytesseract.pytesseract.tesseract_cmd = r'E:/Tesseract/tesseract.exe' # For Windows 
# pytesseract.pytesseract.tesseract_cmd = r'/usr/bin/tesseract' # For Rasp pi

showImages = False
generateCuts = False
extension = ".jpg"

# Multiple Card Test
# image_directory = "assets/SamplePictures/MultipleCardTest"

def take_picture(filename='image.jpg'):
    camera = Picamera2()
    camera.configure(camera.create_still_configuration())
    camera.start()
    time.sleep(2)
    camera.camera_control.set_focus_mode("auto")
    camera.capture_file(filename)

def extract_information(input_str):
    # Split the input string into lines
    input_str.strip()
    input_str = re.sub(r'\n\s*\n', '\n', input_str)
    lines = input_str.split('\n')
    
    if len(lines) < 2:
        return {
        'Identification Number': 'NAN',
        'Set-Name': 'NAN'
        }
    
    # In case tesseract returns an incorrect line 0
    if lines[0].count(' ') > 2 or not re.search(r'\d', lines[0]):
        lines[0] = lines[1]
        lines[1] = lines[2]
    # Extract the identification number from the first line
    first_line = lines[0].strip()

    # 001/216 C for example
    if r'/' in first_line:
        id_part = first_line.split(' ')[0].strip()
        id_part = process_string(id_part)
        id_part = id_part[:3]
    # C 0124 for example
    elif re.search('\d',first_line.split(' ')[-1]):
        id_part = first_line.split(' ')[-1].strip()
        id_part = process_string(id_part)
    # 1234 C for example
    else:
        id_part = first_line.split(' ')[0].strip()
        id_part = process_string(id_part)

    # Extract the set-name from the second line
    second_line = lines[1].strip()
    set_name = second_line.split(' ')[0]
    
    return id_part, set_name

def process_string(s):
    # Define the patterns to check for
    patterns = ['O0', 'S5']
    # Check if any of the patterns are found in the string
    found_pattern = any(pattern in s for pattern in patterns)

    if found_pattern:
        # If patterns are found, remove the specific characters in the patterns
        # For pattern "O0", remove the 'O', for "S5", remove the 'S'
        s = re.sub(r'O0', '0', s)
        s = re.sub(r'S5', '5', s)

    # Then replace 'O' with '0' and 'S' with '5'
    s = s.replace('O', '0')
    s = s.replace('S', '5')
    return s

def prepare_image(file):
    im = cv.imread(file)
    # cut magic card from background
    im2 = cv.cvtColor(im, cv.COLOR_BGR2GRAY)
    im2 = cv.Canny(im2,200,255)
    contours, _ = cv.findContours(im2, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE) #for magic: cv.RETR_EXTERNAL
    datalist = list()
    for contour in contours:
        x,y,w,h = cv.boundingRect(contour) # (x, y, w, h)
        data = [x,y,w,h]
        datalist.append(data)
    sortedDatalist = sorted(datalist, key=lambda x: x[2] * x[3])
    biggest = sortedDatalist.pop()

    x, y, w, h = biggest
    cv.rectangle(im, (x, y), (x + w, y + h), (0, 255, 0), 2)
    if showImages:
        cv.namedWindow('Resizable Image', cv.WINDOW_NORMAL)
        cv.imshow('Resizable Image',im)
        cv.waitKey(0)
        cv.destroyAllWindows

    im = im[biggest[1]:biggest[1]+biggest[3], biggest[0]:biggest[0]+biggest[2]]
    im =cv.resize(im, (2200, 3000)) 
    h,w,x = im.shape
    im = im[int(9*h/10):int(10*h/10), int(0*w/10):int(3*w/10)] # has to be adjusted according to the sample picture (Assuming the prototype generates similar pictures, these values won't have to be adjusted anymore)
    #if showImages:
    #    cv.imshow("Original",im)
    #    cv.waitKey(0)
    #    cv.destroyAllWindows
    
    return cv.cvtColor(im, cv.COLOR_BGR2RGB)

def clear_file(file_path):
    with open(file_path, 'w') as file:
        pass

def get_card_scryfall(set_name, card_number):
    query = f"set:{set_name}+number:{card_number}"
    url = f"https://api.scryfall.com/cards/search?q={query}"
    response = requests.get(url)

    if response.status_code == 200:
        card_data = response.json()
        if card_data['object'] == 'list' and card_data['total_cards'] > 0:
            card = card_data['data'][0]
            return {
                'name': card['name'],
                'collector_number': card['collector_number'],
                'set_name': card['set_name']
            }
        else:
            raise ValueError("Card not found")
    else:
         raise ValueError("Card not found")

# temporary for tests
# E:\MagicCardScanner\MagicCardScanner\assets\ScanedImages path for pi
output_file = "test_output.txt"
clear_file(output_file)

# check if new image was added
filename = 'CardToScan.jpg'
take_picture(filename)
error_counter = 0
while error_counter < 5:
    time.sleep(0.1)
    try:
        im = prepare_image(filename)
        extractedText = pytesseract.image_to_string(im)
        id, set_name = extract_information(extractedText)
        scryfall_data = get_card_scryfall(set_name, id)
        with open(output_file, 'a') as file:
            file.writelines(str(scryfall_data)+'\n')
        error_counter = 5
    except Exception as e:
        error_counter += 1
        if error_counter == 5:
            with open(output_file, 'a') as file:
                print(f'Filename: {filename},\n extractedText:\n {extractedText}')
                file.writelines('CardNotFound or CardScannerImage not correctly prepared \n')
            # request new image from pi
            # remove image from folder
            # break
        
        # send response to pi
        # remove image from folder

# potential improvements. After first or second failed iteration, change card processing