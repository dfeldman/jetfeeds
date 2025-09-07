#!/usr/bin/env python3
"""
Joke classifier using LM Studio's local server
"""
import openai
import sys

# Use LM Studio's local server
client = openai.OpenAI(
    base_url="http://localhost:1234/v1",
    api_key="not-needed"
)

def classify_joke(input_text):
    """Classify whether a given text is a joke or not."""
    # Prompt template
    system_prompt = "You are a classifier that determines whether a given post is a joke or not. Respond with ONLY 'Joke' or 'Not a joke' - no other text."
    user_prompt = f"Text: {input_text}\n\nClassification:"

    try:
        # Call local GPT model via LM Studio
        response = client.chat.completions.create(
            model="local-model",  # replace with your actual model name if needed
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            temperature=0.0,  # deterministic output
            max_tokens=10,  # Limit response length
        )

        # Output classification result
        result = response.choices[0].message.content.strip()
        
        # Clean up the result to ensure it's one of the expected values
        if "joke" in result.lower():
            if "not" in result.lower():
                return "Not a joke"
            else:
                return "Joke"
        else:
            return "Not a joke"  # Default to not a joke if unclear
            
    except Exception as e:
        print(f"Error classifying text: {e}")
        return "Error"

if __name__ == "__main__":
    # Input: string from command line or prompt
    if len(sys.argv) > 1:
        input_text = " ".join(sys.argv[1:])
    else:
        input_text = input("Enter text to classify: ")

    result = classify_joke(input_text)
    print(f"Classification: {result}")
